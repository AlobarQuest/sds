"""The client's paths, which Change Manager calls: read the record, add an answer or an acceptance,
add a request, and cancel a work (HQ decisions D-105, D-109, D-129, and D-132).

Change Manager's credential opens them all (D-131), as it opens the Warden's reads
(`sds.instance.web.wardens_read`) and the Warden's acts (`sds.instance.web.wardens_paths`). The
steps they share are `sds.instance.web.arriving`'s.

- `GET /record`, `GET /record/work`, `GET /record/onboarding`, and `GET /record/parts` give the
  client a page of their works, one work, one onboarding, and what's in force for each member, as
  `sds.instance.web.record_read` states. They read no body.

- `POST /answers` takes an approval or an acceptance, told apart by `round`. A body whose fields
  hold `round` is the client's acceptance of that round: `work`, `round`, `answer` (`accept` or
  `not_accept`), and `reason` (optional, and only with `not_accept`), given to
  `sds.release.add_an_acceptance`. Every other body is an answer to a proposal version: `work`,
  `number`, `fingerprint` (as `sha256:<hex>`), `answer` (`approve` or `refuse`), and `reason`
  (optional), given to `sds.decide.add_an_answer`. A body whose fields hold `member` is the
  client's answer to the onboarding proposed for that member (D-174): `member`, `fingerprint`,
  `answer`, and `reason` (optional), given to `sds.instance.web.onboarding_answer`. A body whose
  fields hold `exposure` is the client's mark that an exposed credential SDS can't rotate is
  rotated: `exposure`, the notice's name, and `answer` (`rotated`), given to
  `sds.instance.web.exposure_answer`. A body whose fields hold `directive` or `version_limit` is the
  client's change to that part of a member (rule 7): `member`, `directive`, the kind of change, or
  `version_limit`, the dependency, `answer` (`set` or `remove`), `below` (only to set a limit), and
  `changes`, how many the page showed, given to `sds.instance.web.part_change`. Each takes only
  its own fields: a body with a field its kind doesn't take, such as `round` with `number`, arrives
  with none, and is refused after the token's check.
- `POST /requests` takes `name`, `text`, and `member`, and gives them to `sds.intake.add_a_request`,
  with the client's members.
- `POST /cancels` takes `work`, the work's name, and gives it to
  `sds.orchestrator.cancel_my_work`, which says which work the client may cancel, whatever a page
  showed: never one a house rule approved (rule 8), nor one that came in because something happened
  and isn't approved (D-114), nor one whose Release started.

Each call is checked as `sds.instance.web.arriving` states (rule 30): Change Manager's credential
first, then the bearer token, then the body. The reads take only the first two, and then their own
token check, with the client's checker, which takes only the client's login: the person it names is
the client's, since the instance holds one client. A read compares nothing more between that person
and the client's members.

A request's members are read before `add_a_request` runs, so they're read for a call whose token
the path then refuses; nothing of them reaches that caller. The time is the instance's clock, never
one that arrives; a clock that gives no time with a zone is the instance's fault, so the answer is
couldn't check. Who acted is the person the login checker names (rule 11): the credential only
opens the paths, and is never who acted.

Each answer has its own status, as `arriving.reply` gives it: stored 200, refused 400, and couldn't
check 503 (build quality 2). The reply says only which, and for a refusal the `Refusal` member's
name: never the reason, the token, or what arrived (rule 23). One log line names the path, the
answer, and the refusal.

A read's answers and log lines are `record_read`'s, with this path's prefix.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Final, Protocol

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sds.decide.add_an_answer import AnswerArrival, add_an_answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import Fingerprint, SecretValue
from sds.instance.web.arriving import (
    OpenedCall,
    arrived,
    given,
    only,
    opened,
    ready,
    reply,
)
from sds.instance.web.exposure_answer import MarkArrival, add_a_mark
from sds.instance.web.may_do import the_client_may
from sds.instance.web.onboarding_answer import OnboardingAnswerArrival, add_an_onboarding_answer
from sds.instance.web.part_change import PartArrival, change_a_part
from sds.instance.web.record_read import Reader, Reads, members_of
from sds.instance.web.wire import (
    ACCEPTANCE_FIELDS,
    ANSWER,
    ANSWER_FIELDS,
    ANSWERS,
    BELOW,
    CANCEL_FIELDS,
    CANCELS,
    CHANGES,
    CLIENTS_READS,
    DIRECTIVE,
    DIRECTIVE_FIELDS,
    EXPOSURE,
    EXPOSURE_FIELDS,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    MEMBER,
    NAME,
    NUMBER,
    ONBOARDING_ANSWER_FIELDS,
    REASON,
    REQUEST_FIELDS,
    REQUESTS,
    ROUND,
    TEXT,
    VERSION_LIMIT,
    VERSION_LIMIT_FIELDS,
    WORK,
)
from sds.intake.add_a_request import Request as RequestArrival
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import IntakeAnswer
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.entries import Answer
from sds.orchestrator.record import Record
from sds.record.onboardings import Onboardings
from sds.record.work_pages import WaitsFor, WorkPages
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance

PREFIX: Final = "client path"


class ReadsAndAdds(Record, WorkPages, Protocol):
    """The record the paths add to, and read by the page and by the work."""


def client_paths(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: ReadsAndAdds,
    members: Callable[[], object],
    onboardings: Onboardings,
    clock: Callable[[], datetime],
) -> APIRouter:
    """`members` gives the client's members, a `Portfolio` or `Unread`; `onboardings` is the
    client's member record; `clock` gives the time, with a zone."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the client's paths are opened only by Change Manager's credential check")
    routes = APIRouter()
    call_of = arrived(credential, PREFIX)

    @routes.post(ANSWERS)
    def add_answer(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, ANSWERS, taken)
        token, at = taken
        if ROUND in call.fields:
            return reply(PREFIX, ANSWERS, _acceptance(record, checker, call, token, at))
        if DIRECTIVE in call.fields or VERSION_LIMIT in call.fields:
            return reply(PREFIX, ANSWERS, _part(onboardings, checker, call, token, at))
        if MEMBER in call.fields:
            return reply(PREFIX, ANSWERS, _onboarding(onboardings, checker, call, token, at))
        if EXPOSURE in call.fields:
            fields = only(call.fields, EXPOSURE_FIELDS)
            mark = MarkArrival(
                exposure=given(fields, EXPOSURE), answer=given(fields, ANSWER), token=token, at=at
            )
            return reply(PREFIX, ANSWERS, add_a_mark(record, checker, mark))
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
        theirs = members_of(PREFIX, REQUESTS, members)
        return reply(PREFIX, REQUESTS, add_a_request(record, checker, theirs, request))

    _add_the_cancel(routes, call_of, checker, record, clock)
    reader = Reader(
        prefix=PREFIX,
        paths=CLIENTS_READS,
        checker=checker,
        expects=ActorKind.PERSON_AT_THE_CLIENT,
        waits_for=frozenset({WaitsFor.THE_CLIENT}),
        limits=lambda: None,
        may_do=the_client_may,
        switches=False,
    )
    Reads(reader, record, members, onboardings).add_to(routes, opened(credential, PREFIX))
    return routes


def _add_the_cancel(
    routes: APIRouter,
    call_of: Callable[..., Awaitable[OpenedCall]],
    checker: ChecksALogin,
    record: Record,
    clock: Callable[[], datetime],
) -> None:
    """The client's cancel of a work of theirs, given to `cancel_my_work`."""

    @routes.post(CANCELS)
    def cancel(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, CANCELS, taken)
        token, at = taken
        named = given(only(call.fields, CANCEL_FIELDS), WORK)
        arrival = CancelArrival(work=named, token=token, at=at)
        return reply(PREFIX, CANCELS, cancel_my_work(record, checker, arrival))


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


def _onboarding(
    onboardings: Onboardings,
    checker: ChecksALogin,
    call: OpenedCall,
    token: SecretValue,
    at: datetime,
) -> IntakeAnswer:
    """The client's answer to an onboarding proposed, given to `add_an_onboarding_answer`."""
    fields = only(call.fields, ONBOARDING_ANSWER_FIELDS)
    answer = OnboardingAnswerArrival(
        member=given(fields, MEMBER),
        fingerprint=_fingerprint(given(fields, FINGERPRINT)),
        answer=_from_values(Answer, given(fields, ANSWER)),
        reason=given(fields, REASON),
        token=token,
        at=at,
    )
    return add_an_onboarding_answer(onboardings, checker, answer)


def _part(
    onboardings: Onboardings,
    checker: ChecksALogin,
    call: OpenedCall,
    token: SecretValue,
    at: datetime,
) -> IntakeAnswer:
    """The client's change to a directive or a version limit, given to `change_a_part`."""
    taken = DIRECTIVE_FIELDS if DIRECTIVE in call.fields else VERSION_LIMIT_FIELDS
    fields = only(call.fields, taken)
    change = PartArrival(
        member=given(fields, MEMBER),
        directive=given(fields, DIRECTIVE),
        version_limit=given(fields, VERSION_LIMIT),
        answer=given(fields, ANSWER),
        below=given(fields, BELOW),
        changes=given(fields, CHANGES),
        token=token,
        at=at,
    )
    return change_a_part(onboardings, checker, change)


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
