"""The Warden's acts, and their switch of a house rule, beside the client's paths and the
Warden's reads (HQ decisions D-128 and D-131). Change Manager's credential opens it too, and it
takes only the Warden's login, on a token made for the Warden's system-wide view.

- `POST /closes` takes `work`, the work's name, and gives it to
  `sds.orchestrator.close_the_work.close_the_work` as a `CloseArrival`, with the token and the
  instance's time. The Warden closes unfinished work that's stopped or past its time limit, at any
  stage, a request that came to the Warden, work that Make raised as stuck (D-165), work that
  Release raised as stuck (D-127), work that Watch and report raised as stuck after a failed health
  check, when a step of the rollback was refused, failed, or couldn't be checked (D-158, D-162), or
  held work (D-156). They close a second time work closed or cancelled that SDS stopped at Make or
  later, or that's past Watch and report's time limit (D-153).
- `POST /retries` takes `work`, the work's name, and `round`, the round where the work stands, and
  gives them to `sds.orchestrator.retry_the_work.retry_the_work` as a `RetryArrival`, with the token
  and the instance's time. The Warden retries Propose on a request past its time limit whose drafts
  used every try with no reply kept, Make on work that Make raised as stuck (D-165),
  Release on work that Release raised as stuck (D-127), or on work waiting at Release past its time
  limit (D-144, D-145), and Watch and report on work it raised as stuck in any of those ways
  (D-158, D-162), or on work waiting there past its time limit on a failed health check after the
  release that SDS couldn't say was failing before the merge, for a candidate with no statement,
  whose retry asks for the rollback and the hold (D-157 A). They also retry work closed or cancelled
  that SDS stopped at Make or later, which lifts the stop (D-153).
- `POST /lifts` takes `work`, the work's name, and `round`, the round of the hold it lifts, and
  gives them to `sds.orchestrator.lift_the_hold.lift_the_hold` as a `LiftArrival`, with the token
  and the instance's time. The Warden lifts the hold on work Watch and report held (rule 36,
  D-156): work whose change was rolled back goes round again at Make, and work held with nothing
  rolled back is lifted only once it's closed or cancelled, and ends there (D-156 change 4).

- `POST /switches` takes `member`, `house_rule`, 4 or 5, `on`, true or false, `reason`, and
  `changes`, how many switches of the rule the page showed, and gives them to
  `sds.instance.web.house_rule_switch` as a `SwitchArrival`, with the token and the instance's time.
  The Warden turns the rule off or on again for the one member (rule 8). It adds a
  `HouseRuleSwitched`, and nothing else, and no other path adds one.

The close and the retry read the time limit of the stage where the work stands from the
`TimeLimits` the path is given, at the instance's time; the lift reads no time limit.
The Warden's page in Change Manager calls each, where `sds.instance.web.may_do` says the Warden may.

A call is checked as `sds.instance.web.arriving` states (rule 30): the credential first, then the
bearer token, then the body. `close_the_work`, `retry_the_work`, `lift_the_hold`, and
`switch_a_house_rule` each check the token with the Warden's login checker before they read a field;
the client's login checker never sees this path. Each names the Warden the checker names (rule 11),
and adds no approval, answer, or directive (rule 7).

The answers are the client's paths' statuses: stored 200, refused 400 naming the `Refusal` member,
and couldn't check 503 (build quality 2). No reply or log line repeats the work's name, the token,
or the body (rule 23); a line names only the path, the answer, and the refusal.
"""

from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import Annotated, Final

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.instance.web.arriving import OpenedCall, arrived, given, only, ready, reply
from sds.instance.web.house_rule_switch import SwitchArrival, switch_a_house_rule
from sds.instance.web.wire import (
    CHANGES,
    CLOSE_FIELDS,
    CLOSES,
    HOUSE_RULE,
    LIFT_FIELDS,
    LIFTS,
    MEMBER,
    ON,
    REASON,
    RETRIES,
    RETRY_FIELDS,
    SWITCH_FIELDS,
    SWITCHES,
)
from sds.intake.answers import IntakeAnswer
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.one_act import Arrival
from sds.orchestrator.record import Record
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.record.onboardings import Onboardings

PREFIX: Final = "Warden's path"


def wardens_paths(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: Record,
    onboardings: Onboardings,
    clock: Callable[[], datetime],
    *,
    limits: TimeLimits,
    draft_tries: int,
) -> APIRouter:
    """`checker` checks the Warden's login token; `onboardings` is the client's member record, which
    the switch reads and adds to; `clock` gives the time, with a zone; `limits` are
    the stages' time limits; `draft_tries` is how many tries a draft at Propose gets, which the
    retry reads."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the Warden's path is opened only by Change Manager's credential check")
    routes = APIRouter()
    call_of = arrived(credential, PREFIX)

    def one_work(
        call: OpenedCall,
        path: str,
        taken_fields: frozenset[str],
        arrival: type[Arrival],
        act: Callable[[Record, ChecksALogin, object], IntakeAnswer],
    ) -> JSONResponse:
        """The Warden's act on one work, named by the body's `work`. Each field the path takes is
        given to the arrival under its own name, as it arrived, or None when it didn't."""
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, path, taken)
        token, at = taken
        fields = only(call.fields, taken_fields)
        named = {name: given(fields, name) for name in taken_fields}
        sent = arrival(**named, token=token, at=at)
        return reply(PREFIX, path, act(record, checker, sent))

    @routes.post(CLOSES)
    def close(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        act = partial(close_the_work, limits=limits)
        return one_work(call, CLOSES, CLOSE_FIELDS, CloseArrival, act)

    @routes.post(RETRIES)
    def retry(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        act = partial(retry_the_work, limits=limits, draft_tries=draft_tries)
        return one_work(call, RETRIES, RETRY_FIELDS, RetryArrival, act)

    @routes.post(LIFTS)
    def lift(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        return one_work(call, LIFTS, LIFT_FIELDS, LiftArrival, lift_the_hold)

    @routes.post(SWITCHES)
    def switch(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, SWITCHES, taken)
        token, at = taken
        fields = only(call.fields, SWITCH_FIELDS)
        sent = SwitchArrival(
            member=given(fields, MEMBER),
            house_rule=given(fields, HOUSE_RULE),
            on=given(fields, ON),
            reason=given(fields, REASON),
            changes=given(fields, CHANGES),
            token=token,
            at=at,
        )
        return reply(PREFIX, SWITCHES, switch_a_house_rule(onboardings, checker, sent))

    return routes
