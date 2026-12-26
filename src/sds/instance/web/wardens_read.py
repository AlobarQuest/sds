"""The Warden's reads: `GET /warden/record`, `GET /warden/record/work`,
`GET /warden/record/onboarding`, and `GET /warden/record/parts`, beside the client's paths and the
Warden's act (HQ decisions D-128, D-129, and D-131).

They give this instance's client's works, by the page and one at a time, one onboarding, and what's
in force for each member, to the Warden, for Change Manager's Warden's view. They're in the forms
the client's reads give them, but that each member's house rules come with their switches and
reasons, which the client isn't shown. The works that wait are those that wait for the client or for
the Warden, work past its time limit among the Warden's, and one work says which of the Warden's
acts it would take now (`sds.instance.web.may_do`). Change Manager's credential opens them, as it
opens every path, and they take only the Warden's login on a token made for the Warden's system-wide
view: the Warden's login checker checks the token, and the client's never sees these paths. The
client's reads refuse the Warden's token in the same way.

They're checked as `sds.instance.web.arriving` states (rule 30): the credential, then the bearer
token, and no body is read. Then they're `sds.instance.web.record_read`'s reads, expecting the
Warden. A read isn't an act: it adds nothing to the record, and names no one in it (rule 11).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Final

from fastapi import APIRouter

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.instance.web.arriving import opened
from sds.instance.web.may_do import TheWardenMay
from sds.instance.web.record_read import Reader, Reads
from sds.instance.web.wire import WARDENS_READS
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.limits import TimeLimits
from sds.record.onboardings import Onboardings
from sds.record.work_pages import WaitsFor, WorkPages

PREFIX: Final = "Warden's path"


def wardens_read(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: WorkPages,
    members: Callable[[], object],
    onboardings: Onboardings,
    clock: Callable[[], datetime],
    *,
    limits: TimeLimits,
    draft_tries: int,
) -> APIRouter:
    """`checker` checks the Warden's login token; `members` gives the client's members, a
    `Portfolio` or `Unread`; `onboardings` is the client's member record, read only; `clock` gives
    the time, with a zone; `limits` are the stages' time limits; `draft_tries` is how many
    tries a draft at Propose gets."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the Warden's reads are opened only by Change Manager's credential check")
    routes = APIRouter()
    may_do = TheWardenMay(limits, clock, draft_tries=draft_tries)
    reader = Reader(
        prefix=PREFIX,
        paths=WARDENS_READS,
        checker=checker,
        expects=ActorKind.WARDEN,
        waits_for=frozenset(WaitsFor),
        limits=may_do.limits_now,
        may_do=may_do,
        switches=True,
    )
    Reads(reader, record, members, onboardings).add_to(routes, opened(credential, PREFIX))
    return routes
