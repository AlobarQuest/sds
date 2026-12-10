"""Whether work is waiting at Release: the Warden's retry and close both read it (HQ decisions D-144
and D-145).

Work waits at Release when the app hasn't reported the merged commit by Release's time limit, or a
Release call couldn't check after rule 21's tries. It's raised to the Warden as an alert past its
limit. Here it's read from where the work stands and whether it's past its limit, and nothing else:
work at Release past Release's limit that isn't stuck, finished, closed, cancelled, or stopped.
"""

from datetime import datetime

from sds.orchestrator.limits import PastLimit, TimeLimits
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage


def past_its_limit(limits: TimeLimits, place: Place, at: datetime) -> PastLimit | None:
    """`limits.past` at the act's time. A time before the work's arrival is read as not past, so an
    act refuses the work as not waiting rather than raise."""
    if at < place.arrived_at:
        return None
    return limits.past(place, at)


def is_waiting(place: Place, past: PastLimit | None) -> bool:
    return (
        past is not None
        and place.stage is Stage.RELEASE
        and place.stuck is None
        and not place.finished
        and place.closed is None
        and place.cancelled is None
        and place.stopped is None
    )
