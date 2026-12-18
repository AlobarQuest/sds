"""Who may close a work, read from where it stands and whether it's past its limit, and nothing else
(D-109, D-144, D-145, D-152, D-153, D-156).

The Warden may close work that came to them: a request that came to the Warden at Propose, because
it's too big, too vague, or not offered. The Warden may also close work that SDS raised as stuck,
whichever door it came in by: Make raises work as stuck when the landlord or GitHub refuses an ask
Make needs for the candidate, the install fails or times out, the launch is gone before the round's
commit is written, the launch's files hold a symlink, or the toolchain's module refuses the member's
manifest (D-165), and a close of it goes on to Watch and report, which deletes any round branch
(D-148); Release raises work as stuck when GitHub refuses its write for its own reason (D-127), when
the landlord refuses a set of a setting (D-160) or the deploy (D-143), or when the default branch's
head moved past the merge before the sets or the deploy (D-147); a close of work stuck at Release
says which settings Release had set and hadn't deployed (`sds.orchestrator.stage_account`); Watch
and report raises work as stuck after a failed health check when the rollback is refused (D-158),
when the default branch's head moved off the revert before its deploy, or when the landlord refuses
the revert's deploy (D-162). A close of work stuck at Watch and report says where the rollback stood
(`sds.orchestrator.stage_account`), and the work ends there as other closed work at Watch and report
does (D-152). And the Warden may close work waiting at Make, at Verify, at Release, or at Watch and
report, past its time limit (`sds.orchestrator.waiting`), whether or not a call there is still out;
a close at Verify goes on to Watch and report, which deletes any round branch (D-148). The
Warden may close held work too, inside Watch and report's limit or past it: work SDS holds at Watch
and report, its change rolled back, or with nothing rolled back for a release that changed a setting
(D-154 addition 3), whose hold the Warden hasn't lifted (D-156). It stays held until the lift, and
the hold ends at the lift, so lifted work is read as any other. A close at Watch and report is that
stage's account: the stage deletes the round branches, reads nothing again, and the work ends
(D-152), for held work once the hold is lifted. Work that's closed, cancelled, or finished is
refused, and so is work that neither came to the Warden, nor is stuck, nor is held, nor is waiting,
nor is stopped. The first of a cancel and a close in the record wins.

The Warden may close work SDS stopped at Make or later, wherever it stands, Watch and report
included (D-150): the close lifts the stop, and the work goes on to Watch and report, which deletes
its round branches (D-148). Closing work stopped before Make isn't built yet, and it's refused in
those words, not refused for good, even when the work came to the Warden too.

The Warden may close a second time work that's closed or cancelled, and that SDS stopped at Watch
and report where it stands (D-153, `stop_on_ended_work`): the second close ends the work there,
and the stage doesn't run again. Any other close of closed or cancelled work is refused, and after
the second close a third is refused as closed, even when the first end was a cancel. Every fact
this reads is in `Place` or the `PastLimit` the act's caller gives, so there's no couldn't check
here.
"""

from enum import Enum

from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import FROM_MAKE, Place, stop_on_ended_work
from sds.orchestrator.waiting import is_waiting


class CantClose(Enum):
    CLOSED = "the work is already closed"
    CANCELLED = "the client cancelled the work"
    STOPPED = "closing work stopped before Make isn't built yet"
    FINISHED = "the work is finished"
    DIDNT_COME_TO_THE_WARDEN = "it didn't come to the Warden"


def refusal_to_close(place: Place, past: PastLimit | None) -> CantClose | None:
    """None: the Warden may close the work. `past` is whether the work is past its limit at the
    close's time."""
    if stop_on_ended_work(place) is not None:
        return None
    if place.closed_by_the_warden:
        return CantClose.CLOSED
    if place.cancelled is not None:
        return CantClose.CANCELLED
    if place.stopped is not None and place.stopped.stage not in FROM_MAKE:
        return CantClose.STOPPED
    if place.finished:
        return CantClose.FINISHED
    if place.stopped is not None:
        return None
    if (
        place.came_to_the_warden is None
        and place.stuck is None
        and place.held_unlifted is None
        and not is_waiting(place, past)
    ):
        return CantClose.DIDNT_COME_TO_THE_WARDEN
    return None
