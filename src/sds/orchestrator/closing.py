"""Who may close a work, read from where it stands and nothing else (D-109).

The Warden may close work that came to them: a request that came to the Warden at Propose, because
it's too big, too vague, or not offered. The Warden may also close work that SDS raised as stuck,
whichever door it came in by: Release raises work as stuck when GitHub refuses its write for its
own reason (D-127). Work that's closed, cancelled, or finished is refused, and so is work that
neither came to the Warden nor is stuck. The first of a cancel and a close in the record wins.

Closing stopped work isn't built yet, and it's refused in those words, not refused for good, even
when the work is stuck too. Every fact this reads is already in `Place`, so there's no couldn't
check here.
"""

from enum import Enum

from sds.orchestrator.place import Place


class CantClose(Enum):
    CLOSED = "the work is already closed"
    CANCELLED = "the client cancelled the work"
    STOPPED = "closing stopped work isn't built yet"
    FINISHED = "the work is finished"
    DIDNT_COME_TO_THE_WARDEN = "it didn't come to the Warden"


def refusal_to_close(place: Place) -> CantClose | None:
    """None: the Warden may close the work."""
    if place.closed is not None:
        return CantClose.CLOSED
    if place.cancelled is not None:
        return CantClose.CANCELLED
    if place.stopped is not None:
        return CantClose.STOPPED
    if place.finished:
        return CantClose.FINISHED
    if place.came_to_the_warden is None and place.stuck is None:
        return CantClose.DIDNT_COME_TO_THE_WARDEN
    return None
