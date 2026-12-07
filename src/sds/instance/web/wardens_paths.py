"""The Warden's act: the fourth path on the instance, beside the client's three (HQ decisions
D-128 and D-131). Change Manager's credential opens it too, and it takes only the Warden's login,
on a token made for the Warden's system-wide view.

- `POST /closes` takes `work`, the work's name, and gives it to
  `sds.orchestrator.close_the_work.close_the_work` as a `CloseArrival`, with the token and the
  instance's time. The Warden closes a request that came to the Warden, or work that Release raised
  as stuck (D-127).

The model's Warden's act also takes a hold's lift and a retry of stuck work. Neither has a route.
Nothing holds work yet, so a lift has nothing to act on. The retry is in the record and Release
(`sds.orchestrator.entries.Retried`), and its route isn't built yet.
Phase 2 builds this path for tests only; no Change Manager page calls it.

A call is checked as `sds.instance.web.arriving` states (rule 30): the credential first, then the
bearer token, then the body. `close_the_work` checks the token with the Warden's login checker
before it reads a field, and the client's login checker never sees this path. The close names the
Warden the checker names (rule 11), and adds no approval, answer, or directive (rule 7).

The answers are the client's paths' statuses: stored 200, refused 400 naming the `Refusal` member,
and couldn't check 503 (build quality 2). No reply or log line repeats the work's name, the token,
or the body (rule 23); a line names only the path, the answer, and the refusal.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Final

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.instance.web.arriving import OpenedCall, arrived, given, only, ready, reply
from sds.intake.answers import IntakeAnswer
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.record import Record

CLOSES: Final = "/closes"
CLOSE_FIELDS: Final = frozenset({"work"})
PREFIX: Final = "Warden's path"


def wardens_paths(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: Record,
    clock: Callable[[], datetime],
) -> APIRouter:
    """`checker` checks the Warden's login token; `clock` gives the time, with a zone."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the Warden's path is opened only by Change Manager's credential check")
    routes = APIRouter()
    call_of = arrived(credential, PREFIX)

    @routes.post(CLOSES)
    def close(call: Annotated[OpenedCall, Depends(call_of)]) -> JSONResponse:
        taken = ready(call, clock)
        if isinstance(taken, IntakeAnswer):
            return reply(PREFIX, CLOSES, taken)
        token, at = taken
        fields = only(call.fields, CLOSE_FIELDS)
        arrival = CloseArrival(work=given(fields, "work"), token=token, at=at)
        return reply(PREFIX, CLOSES, close_the_work(record, checker, arrival))

    return routes
