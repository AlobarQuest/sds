"""The client's paths, which Change Manager calls: read the record, add an answer or an acceptance,
and add a request (HQ decisions D-105, D-129, and D-132).

The instance has four paths, all opened by Change Manager's credential (D-131): these three, and the
Warden's act, `sds.instance.web.wardens_paths`. The steps they share are
`sds.instance.web.arriving`'s.

- `GET /record` gives the client's works, as `sds.record.read_the_record` gives them, in the form
  `sds.instance.web.record_reply` states. It reads no body.

- `POST /answers` takes an approval or an acceptance, told apart by `round`. A body whose fields
  hold `round` is the client's acceptance of that round: `work`, `round`, `answer` (`accept` or
  `not_accept`), and `reason` (optional, and only with `not_accept`), given to
  `sds.release.add_an_acceptance`. Every other body is an answer to a proposal version: `work`,
  `number`, `fingerprint` (as `sha256:<hex>`), `answer` (`approve` or `refuse`), and `reason`
  (optional), given to `sds.decide.add_an_answer`. Each takes only its own fields: a body with a
  field its kind doesn't take, such as `round` with `number`, arrives with none, and is refused
  after the token's check.
- `POST /requests` takes `name`, `text`, and `member`, and gives them to `sds.intake.add_a_request`,
  with the client's members.

Each call is checked as `sds.instance.web.arriving` states (rule 30): Change Manager's credential
first, then the bearer token, then the body. The read route takes only the first two, and then its
own token check.

The read route checks the token with `sds.intake.keeping.who_asked` before it reads the members or
the record, so a refused token reads neither. The person the checker names is the client's: the
instance holds one client, and the checker takes only that client's login. The read compares
nothing more between that person and the client's members.

A request's members are read before `add_a_request` runs, so they're read for a call whose token
the path then refuses; nothing of them reaches that caller. The time is the instance's clock, never
one that arrives; a clock that gives no time with a zone is the instance's fault, so the answer is
couldn't check. Who acted is the person the login checker names (rule 11): the credential only
opens the paths, and is never who acted.

Each answer has its own status, as `arriving.reply` gives it: stored 200, refused 400, and couldn't
check 503 (build quality 2). The reply says only which, and for a refusal the `Refusal` member's
name: never the reason, the token, or what arrived (rule 23). One log line names the path, the
answer, and the refusal.

A read gives the client's works with 200. Its token refused is 400, naming the `Refusal` member.
Couldn't check is 503: a checker that couldn't check, members or a record that couldn't be read, or
a work that can't go in the reply. The log line names why the record couldn't be read, or the
error's type when a work can't go in the reply, and never the error's text, which can repeat an
entry. Each work that couldn't be read is logged by why and the error's type, which only the log
holds. A read that gives the works logs how many it gave, and nothing they hold, and its reply
says that no cache may keep it.
"""

from collections.abc import Callable
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Annotated, Any, Final, Protocol

import structlog
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sds.decide.add_an_answer import AnswerArrival, add_an_answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.instance.web.arriving import (
    NO_TOKEN,
    OpenedCall,
    arrived,
    given,
    only,
    opened,
    ready,
    reply,
)
from sds.instance.web.record_reply import reply_of
from sds.instance.web.wire import (
    ACCEPTANCE_FIELDS,
    ANSWER,
    ANSWER_FIELDS,
    ANSWERS,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    MEMBER,
    NAME,
    NUMBER,
    REASON,
    RECORD,
    REQUEST_FIELDS,
    REQUESTS,
    ROUND,
    TEXT,
    WORK,
)
from sds.intake.add_a_request import Request as RequestArrival
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import IntakeAnswer, couldnt_check
from sds.intake.keeping import ChecksALogin, who_asked
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.orchestrator.record import Record
from sds.record.read_the_record import ShownWork, UnreadWork, read_the_record
from sds.record.work_list import WorkList
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance

NOT_CACHED: Final = MappingProxyType({"Cache-Control": "no-store"})
NOT_READ: Final = couldnt_check("the record couldn't be read for the client")

PREFIX: Final = "client path"

LOG = structlog.get_logger(__name__)


class ReadsAndAdds(Record, WorkList, Protocol):
    """The record the paths add to, and read every work of."""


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
    token_of, call_of = opened(credential, PREFIX), arrived(credential, PREFIX)

    @routes.post(ANSWERS)
    def add_answer(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, ANSWERS, taken)
        token, at = taken
        if ROUND in call.fields:
            return reply(PREFIX, ANSWERS, _acceptance(record, checker, call, token, at))
        fields = only(call.fields, ANSWER_FIELDS)
        answer = AnswerArrival(
            work=given(fields, WORK),
            number=given(fields, NUMBER),
            fingerprint=_fingerprint(given(fields, FINGERPRINT)),
            answer=_from_values(Answer, given(fields, ANSWER)),
            reason=given(fields, REASON),
            token=token,
            at=at,
        )
        return reply(PREFIX, ANSWERS, add_an_answer(record, checker, answer))

    @routes.post(REQUESTS)
    def add_request(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, REQUESTS, taken)
        token, at = taken
        fields = only(call.fields, REQUEST_FIELDS)
        request = RequestArrival(
            name=given(fields, NAME),
            text=given(fields, TEXT),
            member=given(fields, MEMBER),
            token=token,
            at=at,
        )
        return reply(
            PREFIX, REQUESTS, add_a_request(record, checker, _members(REQUESTS, members), request)
        )

    @routes.get(RECORD)
    def read_record(token: Annotated[SecretValue | None, Depends(token_of)]) -> JSONResponse:
        return _read(checker, record, members, token)

    return routes


def _acceptance(
    record: Record, checker: ChecksALogin, call: OpenedCall, token: SecretValue, at: datetime
) -> IntakeAnswer:
    """The client's acceptance of a round, given to `add_an_acceptance`."""
    fields = only(call.fields, ACCEPTANCE_FIELDS)
    acceptance = AcceptanceArrival(
        work=given(fields, WORK),
        round=given(fields, ROUND),
        answer=_from_values(Acceptance, given(fields, ANSWER)),
        reason=given(fields, REASON),
        token=token,
        at=at,
    )
    return add_an_acceptance(record, checker, acceptance)


def _fingerprint(given: Any) -> Any:
    """A `Fingerprint` from `sha256:<hex>`; anything else as it arrived, for the path to refuse."""
    if isinstance(given, str) and given.startswith(FINGERPRINT_PREFIX):
        try:
            return Fingerprint(given.removeprefix(FINGERPRINT_PREFIX))
        except ValueError:
            # Not swallowed: the text goes on as it arrived, and the path refuses it by name.
            return given
    return given


def _from_values[E: Enum](kind: type[E], given: Any) -> E | Any:
    """The member of `kind` whose value arrived; anything else as it arrived, for the path to
    refuse."""
    return next((member for member in kind if member.value == given), given)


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
        return reply(PREFIX, RECORD, NO_TOKEN)
    who = who_asked(checker, token, expects=ActorKind.PERSON_AT_THE_CLIENT)
    if isinstance(who, IntakeAnswer):
        return reply(PREFIX, RECORD, who)
    try:
        works = read_the_record(record, _members(RECORD, members))
    except Exception as error:
        # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
        # the answer is couldn't check.
        LOG.warning("client path record unread", path=RECORD, error_type=type(error).__name__)
        return reply(PREFIX, RECORD, NOT_READ)
    if isinstance(works, Unread):
        LOG.warning("client path record unread", path=RECORD, reason=works.reason)
        return reply(PREFIX, RECORD, NOT_READ)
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
        return reply(PREFIX, RECORD, NOT_READ)
    unread = [work for work in works if type(work) is UnreadWork]
    for work in unread:
        # The work's name is in the reply; its error goes only here, by its type's name.
        LOG.warning("client path work unread", path=RECORD, why=work.why.name, error=work.error)
    LOG.info("client path read", path=RECORD, works=len(works) - len(unread), unread=len(unread))
    return response
