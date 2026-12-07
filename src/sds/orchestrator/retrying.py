"""Who may retry a work, read from where it stands and nothing else (D-127).

The Warden may retry work that SDS raised as stuck: Release raises work as stuck when GitHub refuses
its merge for its own reason. Work that's closed, cancelled, or finished is refused, and so is work
that isn't stuck. Closed or cancelled work is refused even when a stuck entry stands there, since
the record alone takes a retry of it.

Retrying stopped work isn't built yet, and it's refused in those words, not refused for good, even
when the work is stuck too. Every fact this reads is already in `Place`, so there's no couldn't
check here. The texts a close's refusal says too are the close's (`sds.orchestrator.closing`).
"""

from enum import Enum

from sds.orchestrator.closing import CantClose
from sds.orchestrator.place import Place


class CantRetry(Enum):
    CLOSED = CantClose.CLOSED.value
    CANCELLED = CantClose.CANCELLED.value
    STOPPED = "retrying stopped work isn't built yet"
    FINISHED = CantClose.FINISHED.value
    NOT_STUCK = "the work isn't stuck"


def refusal_to_retry(place: Place) -> CantRetry | None:
    """None: the Warden may retry the work."""
    if place.closed is not None:
        return CantRetry.CLOSED
    if place.cancelled is not None:
        return CantRetry.CANCELLED
    if place.stopped is not None:
        return CantRetry.STOPPED
    if place.finished:
        return CantRetry.FINISHED
    if place.stuck is None:
        return CantRetry.NOT_STUCK
    return None
