"""The client's paths, which Change Manager calls: read the record, add an answer or an acceptance,
and add a request (HQ decisions D-105, D-129, and D-132).

The instance has five paths, all opened by Change Manager's credential (D-131): these three, the
Warden's read (`sds.instance.web.wardens_read`), and the Warden's act
(`sds.instance.web.wardens_paths`). The steps they share are `sds.instance.web.arriving`'s.

- `GET /record` gives the client's works, as `sds.record.read_the_record` gives them, and the
  client's onboardings, as `sds.record.onboardings` gives them, in the form
  `sds.instance.web.record_reply` states. It reads no body.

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
  `sds.instance.web.exposure_answer`. Each takes only
  its own fields: a body with a field its kind doesn't take, such as `round` with `number`, arrives
  with none, and is refused after the token's check.
- `POST /requests` takes `name`, `text`, and `member`, and gives them to `sds.intake.add_a_request`,
  with the client's members.

Each call is checked as `sds.instance.web.arriving` states (rule 30): Change Manager's credential
first, then the bearer token, then the body. The read route takes only the first two, and then its
own token check.

The read route is `sds.instance.web.record_read`'s, with the client's checker, which takes only the
client's login: the person it names is the client's, since the instance holds one client. The read
compares nothing more between that person and the client's members.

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

from collections.abc import Callable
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
from sds.instance.web.onboarding_answer import OnboardingAnswerArrival, add_an_onboarding_answer
from sds.instance.web.record_read import members_of, read_for
from sds.instance.web.wire import (
    ACCEPTANCE_FIELDS,
    ANSWER,
    ANSWER_FIELDS,
    ANSWERS,
    EXPOSURE,
    EXPOSURE_FIELDS,
    FINGERPRINT,
    FINGERPRINT_PREFIX,
    MEMBER,
    NAME,
    NUMBER,
    ONBOARDING_ANSWER_FIELDS,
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
from sds.intake.answers import IntakeAnswer
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer
from sds.orchestrator.record import Record
from sds.record.onboardings import Onboardings
from sds.record.work_list import WorkList
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance

PREFIX: Final = "client path"


class ReadsAndAdds(Record, WorkList, Protocol):
    """The record the paths add to, and read every work of."""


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
    token_of, call_of = opened(credential, PREFIX), arrived(credential, PREFIX)

    @routes.post(ANSWERS)
    def add_answer(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, ANSWERS, taken)
        token, at = taken
        if ROUND in call.fields:
            return reply(PREFIX, ANSWERS, _acceptance(record, checker, call, token, at))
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

    @routes.get(RECORD)
    def read_record(token: Annotated[SecretValue | None, Depends(token_of)]) -> JSONResponse:
        expects = ActorKind.PERSON_AT_THE_CLIENT
        return read_for(PREFIX, RECORD, checker, expects, record, members, onboardings, token)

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
