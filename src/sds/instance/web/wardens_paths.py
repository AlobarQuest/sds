"""The Warden's act: the fourth path on the instance, beside the client's three (HQ decisions
D-128 and D-131). Change Manager's credential opens it too, and it takes only the Warden's login,
on a token made for the Warden's system-wide view.

- `POST /closes` takes `work`, the work's name, and gives it to
  `sds.orchestrator.close_the_work.close_the_work` as a `CloseArrival`, with the token and the
  instance's time. The Warden closes a request that came to the Warden, work that Release raised
  as stuck (D-127), or work waiting at Release past its time limit (D-144, D-145).
- `POST /retries` takes `work`, the work's name, and gives it to
  `sds.orchestrator.retry_the_work.retry_the_work` as a `RetryArrival`, with the token and the
  instance's time. The Warden retries Release on work that Release raised as stuck (D-127), or on
  work waiting at Release past its time limit (D-144, D-145).

Both read Release's time limit from the `TimeLimits` the path is given, at the instance's time.

The model's Warden's act also takes a hold's lift, which has no route yet: Watch and report holds
work whose change it rolled back (rule 36), and the hold stays until the lift is built.
Phase 2 builds this path for tests only; no Change Manager page calls it.

A call is checked as `sds.instance.web.arriving` states (rule 30): the credential first, then the
bearer token, then the body. `close_the_work` checks the token with the Warden's login checker
before it reads a field, and so does `retry_the_work`; the client's login checker never sees this
path. The close and the retry name the Warden the checker names (rule 11), and add no approval,
answer, or directive (rule 7).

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
from sds.intake.answers import IntakeAnswer
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.one_act import Arrival
from sds.orchestrator.record import Record
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work

CLOSES: Final = "/closes"
CLOSE_FIELDS: Final = frozenset({"work"})
RETRIES: Final = "/retries"
RETRY_FIELDS: Final = frozenset({"work"})
PREFIX: Final = "Warden's path"


def wardens_paths(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: Record,
    clock: Callable[[], datetime],
    *,
    limits: TimeLimits,
) -> APIRouter:
    """`checker` checks the Warden's login token; `clock` gives the time, with a zone; `limits` are
    the stages' time limits."""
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
        """The Warden's act on one work, named by the body's `work`."""
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, path, taken)
        token, at = taken
        fields = only(call.fields, taken_fields)
        sent = arrival(work=given(fields, "work"), token=token, at=at)
        return reply(PREFIX, path, act(record, checker, sent))

    @routes.post(CLOSES)
    def close(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        act = partial(close_the_work, limits=limits)
        return one_work(call, CLOSES, CLOSE_FIELDS, CloseArrival, act)

    @routes.post(RETRIES)
    def retry(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        act = partial(retry_the_work, limits=limits)
        return one_work(call, RETRIES, RETRY_FIELDS, RetryArrival, act)

    return routes
