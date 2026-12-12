"""Who may retry a work, read from where it stands and whether it's past its limit, and nothing else
(D-127, D-144, D-145, D-152, D-153).

The Warden may retry work that SDS raised as stuck: Release raises work as stuck when GitHub refuses
its merge for its own reason (D-127), when the landlord refuses the deploy (D-143), or when the
default branch's head moved past the merge before the deploy (D-147); Watch and report raises work
as stuck after a failed health check when the rollback is refused (D-158), when the default branch's
head moved off the revert before its deploy, or when the landlord refuses the revert's deploy
(D-162). The retry of stuck work at Watch and report asks again from the call it's stuck on, and
doesn't read the health address again. The Warden may also retry work waiting at Release past its
time limit (`sds.orchestrator.waiting`), unless a call at Release in its round has no reply yet,
since the conveyor asks that again, or nothing at Release has replied in the round, since the retry
names the latest reply's call. Work that's closed, cancelled, or finished is refused, and so is work
that's neither stuck nor waiting at Release. Work waiting at Watch and report and not stuck is
refused as not waiting at Release, though the Warden may close it (D-152): a retry there is for
stuck work alone. Closed or cancelled work is refused even when a stuck entry stands there, since
the record alone takes a retry of it.

The Warden may retry work that's closed or cancelled, and that SDS stopped at Watch and report
where it stands (D-153): the retry names the stop and lifts it, and the stage runs again
(`stop_to_lift`). Once the Warden has closed the work a second time, a retry is refused as closed,
even when the first end was a cancel. Retrying any other stopped work isn't built yet, and it's
refused in those words, not refused for good, even when the work is stuck too. Every fact this reads
is in `Place` or the `PastLimit` the act's caller gives, so there's no couldn't check here. The
texts a close's refusal
says too are the close's (`sds.orchestrator.closing`).
"""

from enum import Enum

from sds.orchestrator.closing import CantClose
from sds.orchestrator.entries import RETRY_NAMES, Stopped
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, stop_on_ended_work
from sds.orchestrator.waiting import is_waiting_at_release


class CantRetry(Enum):
    CLOSED = CantClose.CLOSED.value
    CANCELLED = CantClose.CANCELLED.value
    STOPPED = "retrying stopped work isn't built yet"
    FINISHED = CantClose.FINISHED.value
    NOT_STUCK_OR_WAITING = (
        "the work isn't stuck at Release or at Watch and report, or waiting at Release past its "
        "time limit"
    )
    A_CALL_IS_OUT = "a call is still out; the conveyor asks it again"
    NOTHING_REPLIED = "nothing at Release has replied in this round"
    ANOTHER_ROUND = "the retry names another round than the one where the work stands"


def refusal_to_retry(place: Place, past: PastLimit | None) -> CantRetry | None:
    """None: the Warden may retry the work. `past` is whether the work is past its limit at the
    retry's time."""
    if stop_to_lift(place) is not None:
        return None
    if place.closed_by_the_warden:
        return CantRetry.CLOSED
    if place.cancelled is not None:
        return CantRetry.CANCELLED
    if place.stopped is not None:
        return CantRetry.STOPPED
    if place.finished:
        return CantRetry.FINISHED
    if place.stuck is not None:
        return None
    if not is_waiting_at_release(place, past):
        return CantRetry.NOT_STUCK_OR_WAITING
    if place.unanswered is not None:
        return CantRetry.A_CALL_IS_OUT
    if place.replied is None:
        return CantRetry.NOTHING_REPLIED
    return None


def stop_to_lift(place: Place) -> Stopped | None:
    """The stop the Warden's retry lifts, where that stage's retry names a stop: the stop on ended
    work (`stop_on_ended_work`, D-153)."""
    if Stopped not in RETRY_NAMES.get(place.stage, ()):
        return None
    return stop_on_ended_work(place)
