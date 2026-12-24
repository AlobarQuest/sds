"""Who may close a work, read from where it stands and whether it's past its limit, and nothing else
(D-109, D-144, D-145, D-150, D-152, D-153, D-156).

The Warden may close any unfinished work that's stopped or past its time limit, at whichever stage
it stands: at Intake, Propose, or Decide; at Verify, whose work may wait for the client's
acceptance; and at Make, Release, or Watch and report. A close before Make ends the work where it
stands; one from Make on goes on to Watch and report, which deletes any round branch (D-148). It
counts whether or not a call is still out.

Inside its limit, the Warden may close work that came to them: a request that came to the Warden at
Propose, because it's too big, too vague, or not offered. The Warden may also close work that SDS
raised as stuck, whichever door it came in by: Make raises work as stuck when the landlord or GitHub
refuses an ask Make needs for the candidate, the install fails or times out, the launch is gone
before the round's commit is written, the launch's files hold a symlink, or the toolchain's module
refuses the member's manifest (D-165), and a close of it goes on to Watch and report, which deletes
any round branch (D-148); Release raises work as stuck when GitHub refuses its write for its own
reason (D-127), when the landlord refuses a set of a setting (D-160) or the deploy (D-143), or when
the default branch's head moved past the merge before the sets or the deploy (D-147); a close of
work stuck at Release says which settings Release had set and hadn't deployed
(`sds.orchestrator.stage_account`); Watch and report raises work as stuck after a failed health
check when a step of the rollback is refused, fails, or can't be checked
(`sds.watch_and_report.revert`, D-158, D-162). A close of work stuck at Watch and report says where
the rollback stood (`sds.orchestrator.stage_account`), and the work ends there as other closed work
at Watch and report does (D-152). The Warden may close held work too, inside Watch and report's
limit or past it: work SDS holds at Watch and report, its change rolled back, or with nothing rolled
back for a release that changed a setting (D-154 addition 3), whose hold the Warden hasn't lifted
(D-156). It stays held until the lift, and the hold ends at the lift, so lifted work is read as any
other. A close at Watch and report is that stage's account: the stage deletes the round branches,
reads nothing again, and the work ends (D-152), for held work once the hold is lifted. Work that's
closed, cancelled, or finished is refused, and so is work that neither came to the Warden, nor is
stuck, nor is held, nor is past its limit, nor is stopped. The first of a cancel and a close in the
record wins.

A close of work SDS stopped lifts the stop (D-150), so stopped work from Make on goes on to Watch
and report as other closed work does.

The Warden may close a second time work that's closed or cancelled, and that SDS stopped at Watch
and report where it stands (D-153, `stop_the_warden_may_act_on`): the second close ends the work
there, and the stage doesn't run again. A second close of work stopped at an earlier stage, or late
at Watch and report with no stop, is read (`sds.orchestrator.place.stop_a_second_close_names`), and
refused here until the last release reads it too (rule 29). Any other close of closed or cancelled
work is refused, and after the second close a third is refused as closed, even when the first end
was a cancel. Every fact this reads is in `Place` or the `PastLimit` the act's caller gives, so
there's no couldn't check here.
"""

from enum import Enum

from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, stop_the_warden_may_act_on


class CantClose(Enum):
    CLOSED = "the work is already closed"
    CANCELLED = "the client cancelled the work"
    FINISHED = "the work is finished"
    DIDNT_COME_TO_THE_WARDEN = "it didn't come to the Warden"


def refusal_to_close(place: Place, past: PastLimit | None) -> CantClose | None:
    """None: the Warden may close the work. `past` is whether the work is past its limit at the
    close's time."""
    if stop_the_warden_may_act_on(place) is not None:
        return None
    if place.closed_by_the_warden:
        return CantClose.CLOSED
    if place.cancelled is not None:
        return CantClose.CANCELLED
    if place.finished:
        return CantClose.FINISHED
    if place.stopped is not None or past is not None:
        return None
    if place.came_to_the_warden or place.stuck or place.held_unlifted:
        return None
    return CantClose.DIDNT_COME_TO_THE_WARDEN
