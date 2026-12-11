"""Whether work is waiting at Release or at Watch and report: the Warden's close reads both, and the
Warden's retry reads Release's alone (HQ decisions D-144, D-145, and D-152).

Work waits at Release when the app hasn't reported the merged commit by Release's time limit, or a
Release call couldn't check after rule 21's tries. It waits at Watch and report when the app
reported another commit, or the read couldn't check after the tries (D-149). Either way, it's
raised to the Warden as an alert past its limit. Here it's read from where the work stands and
whether it's past its limit, and nothing else: work at one of those stages past that stage's limit
that isn't stuck, finished, closed, cancelled, or stopped.
"""

from datetime import datetime

from sds.orchestrator.limits import PastLimit, TimeLimits
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage

WAITS_AT = (Stage.RELEASE, Stage.WATCH_AND_REPORT)


def past_its_limit(limits: TimeLimits, place: Place, at: datetime) -> PastLimit | None:
    """`limits.past` at the act's time. A time before the work's arrival is read as not past, so an
    act refuses the work as not waiting rather than raise."""
    if at < place.arrived_at:
        return None
    return limits.past(place, at)


def is_waiting(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Release or at Watch and report: the Warden may close it."""
    return (
        past is not None
        and place.stage in WAITS_AT
        and place.stuck is None
        and not place.finished
        and place.closed is None
        and place.cancelled is None
        and place.stopped is None
    )


def is_waiting_at_release(place: Place, past: PastLimit | None) -> bool:
    """Waiting at Release: the Warden may retry it, since a retry is a Release entry."""
    return place.stage is Stage.RELEASE and is_waiting(place, past)
