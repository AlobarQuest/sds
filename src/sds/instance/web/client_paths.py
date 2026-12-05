"""The client's paths, which Change Manager calls: read the record, add an answer, and add a request
(HQ decisions D-105 and D-129).

- `GET /record` gives the client's works, as `sds.record.read_the_record` gives them, in the form
  `sds.instance.web.record_reply` states. It reads no body.

- `POST /answers` takes `work`, `number`, `fingerprint` (as `sha256:<hex>`), `answer` (`approve` or
  `refuse`), and `reason` (optional), and gives them to `sds.decide.add_an_answer`.
- `POST /requests` takes `name`, `text`, and `member`, and gives them to `sds.intake.add_a_request`,
  with the client's members.

Each call is checked in this order (rule 30). The first two steps are one step, `_opened`, that
every path takes, and the only one the read route takes before its own token check:

1. **Change Manager's credential,** in the `X-Change-Manager-Credential` header. One header that
   opens the paths goes on. Anything else is a 403 in the error shape, with a log line that says why
   (missing, more than one, blank, or wrong) and never the value. The body isn't read, so a caller
   the credential doesn't prove can't make the instance read a body of any size or shape.
2. **The login token,** in one `Authorization: Bearer <token>` header (the scheme in any case). A
   missing or other one is refused as the login's, and the body isn't read. The path function checks
   the token itself, before it reads a field; nothing here checks it.
3. **The body,** read whole and given to the path as it arrived. A body that isn't one JSON object,
   repeats a name, or holds a field the path doesn't take, arrives with no fields, so the path
   refuses it after its token check. A value that's the wrong type goes to the path as it arrived,
   and the path refuses it by name. Nothing here caps the whole body of a caller the credential
   opened: the path holds each field to its own cap.

The read route checks the token with `sds.intake.keeping.who_asked` before it reads the members or
the record, so a refused token reads neither. The person the checker names is the client's: the
instance holds one client, and the checker takes only that client's login. The read compares
nothing more between that person and the client's members.

A request's members are read before `add_a_request` runs, so they're read for a call whose token
the path then refuses; nothing of them reaches that caller. The time is the instance's clock, never
one that arrives; a clock that gives no time with a zone is the instance's fault, so the answer is
couldn't check. Who acted is the person the login checker names (rule 11): the credential only
opens the paths, and is never who acted.

Each answer has its own status: stored 200, refused 400, and couldn't check 503 (build quality 2).
The reply says only which, and for a refusal the `Refusal` member's name: never the reason, the
token, or what arrived (rule 23). One log line names the path, the answer, and the refusal.

A read gives the client's works with 200. Its token refused is 400, naming the `Refusal` member.
Couldn't check is 503: a checker that couldn't check, members or a record that couldn't be read, or
a work that can't go in the reply. The log line names why the record couldn't be read, or the
error's type when a work can't go in the reply, and never the error's text, which can repeat an
entry. Each work that couldn't be read is logged by why and the error's type, which only the log
holds. A read that gives the works logs how many it gave, and nothing they hold, and its reply
says that no cache may keep it.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Annotated, Any, Final, Protocol

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from sds.decide.add_an_answer import AnswerArrival, add_an_answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.instance.web.record_reply import reply_of
from sds.intake.add_a_request import Request as RequestArrival
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import IntakeAnswer, Refusal, Taken, couldnt_check, refused
from sds.intake.keeping import ChecksALogin, has_a_zone, who_asked
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.orchestrator.record import Record
from sds.record.read_the_record import ShownWork, UnreadWork, read_the_record
from sds.record.work_list import WorkList

CREDENTIAL_HEADER: Final = "X-Change-Manager-Credential"
BEARER: Final = "bearer"
FINGERPRINT_PREFIX: Final = "sha256:"
ANSWERS: Final = "/answers"
REQUESTS: Final = "/requests"
RECORD: Final = "/record"
ANSWER_FIELDS: Final = frozenset({"work", "number", "fingerprint", "answer", "reason"})
REQUEST_FIELDS: Final = frozenset({"name", "text", "member"})
STATUSES: Final = MappingProxyType(
    {Taken.STORED: 200, Taken.REFUSED: 400, Taken.COULDNT_CHECK: 503}
)
NO_FIELDS: Final[Mapping[str, Any]] = MappingProxyType({})
NO_TOKEN: Final = refused(Refusal.LOGIN_REFUSED, "no one bearer token in Authorization")
NO_TIME: Final = couldnt_check("the instance's clock didn't give a time with a zone")
NOT_CACHED: Final = MappingProxyType({"Cache-Control": "no-store"})
NOT_READ: Final = couldnt_check("the record couldn't be read for the client")

LOG = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Arrival:
    """A call the credential opened: its token, or None when it has no one bearer token, and its
    body's fields as JSON gave them, or none."""

    token: SecretValue | None
    fields: Mapping[str, Any]


class ReadsAndAdds(Record, WorkList, Protocol):
    """The record the paths add to, and read every work of."""


class _RepeatedNameError(ValueError):
    """A JSON object names a field twice."""


def client_paths(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: ReadsAndAdds,
    members: Callable[[], object],
    clock: Callable[[], datetime],
) -> APIRouter:
    """`members` gives the client's members, a `Portfolio` or `Unread`; `clock` gives the time,
    with a zone."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the client's paths are opened only by Change Manager's credential check")
    routes = APIRouter()

    def opened(request: Request) -> SecretValue | None:
        return _opened(credential, request)

    async def arrived(
        request: Request, token: Annotated[SecretValue | None, Depends(opened)]
    ) -> Arrival:
        if token is None:
            return Arrival(None, NO_FIELDS)
        return Arrival(token, _fields_of(await request.body()))

    @routes.post(ANSWERS)
    def add_answer(arrival: Annotated[Arrival, Depends(arrived)]) -> JSONResponse:
        ready = _ready(arrival, clock)
        if isinstance(ready, IntakeAnswer):
            return _reply(ANSWERS, ready)
        token, at = ready
        fields = _only(arrival.fields, ANSWER_FIELDS)
        answer = AnswerArrival(
            work=_given(fields, "work"),
            number=_given(fields, "number"),
            fingerprint=_fingerprint(_given(fields, "fingerprint")),
            answer=_answer(_given(fields, "answer")),
            reason=_given(fields, "reason"),
            token=token,
            at=at,
        )
        return _reply(ANSWERS, add_an_answer(record, checker, answer))

    @routes.post(REQUESTS)
    def add_request(arrival: Annotated[Arrival, Depends(arrived)]) -> JSONResponse:
        ready = _ready(arrival, clock)
        if isinstance(ready, IntakeAnswer):
            return _reply(REQUESTS, ready)
        token, at = ready
        fields = _only(arrival.fields, REQUEST_FIELDS)
        request = RequestArrival(
            name=_given(fields, "name"),
            text=_given(fields, "text"),
            member=_given(fields, "member"),
            token=token,
            at=at,
        )
        return _reply(
            REQUESTS, add_a_request(record, checker, _members(REQUESTS, members), request)
        )

    @routes.get(RECORD)
    def read_record(token: Annotated[SecretValue | None, Depends(opened)]) -> JSONResponse:
        return _read(checker, record, members, token)

    return routes


def _opened(credential: ChangeManagerCredential, request: Request) -> SecretValue | None:
    """The token of a call the credential opens, or None when it has no one bearer token. A
    credential that doesn't open the paths is a 403, and nothing else is looked at. Every path takes
    this step first, and the read route takes no other."""
    why = _credential_refusal(credential, request.headers.getlist(CREDENTIAL_HEADER))
    if why:
        LOG.warning("client path credential refused", path=request.url.path, why=why)
        raise HTTPException(403)
    return _bearer(request.headers.getlist("Authorization"))


def _credential_refusal(credential: ChangeManagerCredential, given: list[str]) -> str:
    """Why the headers given don't open the paths, or empty when they do."""
    if not given:
        return "missing"
    if len(given) > 1:
        return "more than one"
    try:
        presented = SecretValue(given[0])
    except ValueError:
        # Not swallowed: a blank credential, or one with space around it, opens nothing.
        return "blank"
    return "" if credential.opens(presented) else "wrong"


def _bearer(given: list[str]) -> SecretValue | None:
    """The token of the one `Authorization: Bearer` header, or None."""
    if len(given) != 1:
        return None
    scheme, _, value = given[0].partition(" ")
    if scheme.lower() != BEARER:
        return None
    try:
        return SecretValue(value)
    except ValueError:
        # Not swallowed: a blank token, or one with space around it, is no token.
        return None


def _fields_of(body: bytes) -> Mapping[str, Any]:
    """The fields of a body that's one JSON object naming each field once; otherwise none."""
    try:
        fields = json.loads(body, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't JSON has no fields, and the path refuses it by name.
        return NO_FIELDS
    return fields if isinstance(fields, dict) else NO_FIELDS


def _once_each(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise _RepeatedNameError("a JSON object names a field twice")
    return fields


def _only(fields: Mapping[str, Any], taken: frozenset[str]) -> Mapping[str, Any]:
    """The fields, when the path takes each; otherwise none, which the path refuses."""
    return fields if fields.keys() <= taken else NO_FIELDS


def _given(fields: Mapping[str, Any], name: str) -> Any:
    """A field as JSON gave it, of any type, or None when it didn't arrive. The path checks it."""
    return fields.get(name)


def _fingerprint(given: Any) -> Any:
    """A `Fingerprint` from `sha256:<hex>`; anything else as it arrived, for the path to refuse."""
    if isinstance(given, str) and given.startswith(FINGERPRINT_PREFIX):
        try:
            return Fingerprint(given.removeprefix(FINGERPRINT_PREFIX))
        except ValueError:
            # Not swallowed: the text goes on as it arrived, and the path refuses it by name.
            return given
    return given


def _answer(given: Any) -> Any:
    """An `Answer` from its value; anything else as it arrived, for the path to refuse."""
    return next((answer for answer in Answer if answer.value == given), given)


def _ready(
    arrival: Arrival, clock: Callable[[], datetime]
) -> tuple[SecretValue, datetime] | IntakeAnswer:
    """The token and the clock's time, or the answer that comes first: no token, or a clock that
    gives no time with a zone, which is the instance's fault, never the caller's refusal."""
    if arrival.token is None:
        return NO_TOKEN
    at = clock()
    if type(at) is datetime and has_a_zone(at):
        return arrival.token, at
    return NO_TIME


def _members(path: str, members: Callable[[], object]) -> object:
    """The client's members, or `Unread` naming the error's type: never its text."""
    try:
        return members()
    except Exception as error:
        # Not swallowed: logged by the error's type, and unread members give couldn't check.
        error_type = type(error).__name__
        LOG.warning("client path members unread", path=path, error_type=error_type)
        return Unread(f"the client's members couldn't be read: {error_type}")


def _read(
    checker: ChecksALogin,
    record: ReadsAndAdds,
    members: Callable[[], object],
    token: SecretValue | None,
) -> JSONResponse:
    """The token is checked before the members or the record are read (rule 30)."""
    if token is None:
        return _reply(RECORD, NO_TOKEN)
    who = who_asked(checker, token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return _reply(RECORD, who)
    try:
        works = read_the_record(record, _members(RECORD, members))
    except Exception as error:
        # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
        # the answer is couldn't check.
        LOG.warning("client path record unread", path=RECORD, error_type=type(error).__name__)
        return _reply(RECORD, NOT_READ)
    if isinstance(works, Unread):
        LOG.warning("client path record unread", path=RECORD, reason=works.reason)
        return _reply(RECORD, NOT_READ)
    return _reply_with(works)


def _reply_with(works: tuple[ShownWork | UnreadWork, ...]) -> JSONResponse:
    """The client's works, or couldn't check when one can't go on the wire."""
    try:
        response = JSONResponse(reply_of(works), headers=NOT_CACHED)
    except Exception as error:
        # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
        # the answer is couldn't check.
        error_type = type(error).__name__
        LOG.warning("client path reply unmade", path=RECORD, error_type=error_type)
        return _reply(RECORD, NOT_READ)
    unread = [work for work in works if type(work) is UnreadWork]
    for work in unread:
        # The work's name is in the reply; its error goes only here, by its type's name.
        LOG.warning("client path work unread", path=RECORD, why=work.why.name, error=work.error)
    LOG.info("client path read", path=RECORD, works=len(works) - len(unread), unread=len(unread))
    return response


def _reply(path: str, answer: IntakeAnswer) -> JSONResponse:
    said = {"taken": answer.taken.value}
    refusal = answer.refusal.name if answer.refusal is not None else None
    if refusal is not None:
        said["refusal"] = refusal
    log = LOG.info if answer.taken is Taken.STORED else LOG.warning
    log("client path answered", path=path, taken=answer.taken.value, refusal=refusal)
    return JSONResponse(said, status_code=STATUSES[answer.taken])
