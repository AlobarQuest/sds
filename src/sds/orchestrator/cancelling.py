"""Who may cancel a work, read from where it stands and nothing else (D-109).

The client may cancel their own work until Release starts: work they asked for, or work they or a
directive approved at Decide. For held work, Release starts again only when the retry's Release
starts, so the client may cancel it from the hold at Watch and report, and once the conveyor has
moved it to Make after the Warden's lift, until the retry's Release starts (D-156,
`Place.release_started`). Between the lift and that move, while the work still stands at Watch and
report, the client's say there is over, and the cancel is refused as the hold lifted, whatever
approved the work. Work a house rule approved isn't theirs to cancel (rule 8). Work that came in
because something happened, with no approval at Decide, isn't theirs to cancel either: they refuse
it at Decide (HQ decision D-114). Nor is work the Warden closed: the first of a cancel and a close
in the record wins. The record reads a cancel of stopped work as ending it (`Place.cancelled`), and
it's refused here until the last release reads it so too (rule 29). A fact that this needs and that
can't be read is couldn't check, never a refusal and never a pass.
"""

from dataclasses import dataclass
from enum import Enum

from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import THE_CLIENTS, Place


class CantCancel(Enum):
    FINISHED = "the work is finished"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is already cancelled"
    CLOSED = "the Warden closed the work"
    RELEASE_STARTED = "the work's Release has started"
    HOLD_LIFTED = "the Warden lifted the hold, and the work hasn't gone round again at Make yet"
    A_HOUSE_RULE = "a house rule approved the work, so it isn't the client's to cancel"
    NOT_APPROVED_AT_DECIDE = (
        "work that came in because something happened, with no approval at Decide, isn't the "
        "client's to cancel; they refuse it at Decide"
    )


@dataclass(frozen=True)
class CouldntRead:
    reason: str


def refusal_to_cancel(place: Place) -> CantCancel | CouldntRead | None:
    """None: the client may cancel the work. A house rule is checked before what allows a cancel,
    so work someone asked for that a house rule approved is refused."""
    refusal = _refusal_once_ended(place)
    if refusal is not None:
        return refusal
    if place.decided in APPROVED_BY.only_when and place.approved_by is None:
        return CouldntRead(APPROVED_BY.unread)
    if place.approved_by is Approval.A_HOUSE_RULE:
        return CantCancel.A_HOUSE_RULE
    if place.approved_by in THE_CLIENTS:
        return None
    if place.door is None:
        return CouldntRead(DOOR.unread)
    if place.door is Door.SOMEONE_ASKED:
        return None
    return CantCancel.NOT_APPROVED_AT_DECIDE


def _refusal_once_ended(place: Place) -> CantCancel | None:
    """What ends the client's say over the work, whatever approved it, or None."""
    if place.cancelled is not None:
        return CantCancel.CANCELLED
    if place.closed is not None:
        return CantCancel.CLOSED
    if place.stopped is not None:
        return CantCancel.STOPPED
    if place.finished:
        return CantCancel.FINISHED
    if place.release_started:
        return CantCancel.RELEASE_STARTED
    if place.lifted is not None:
        return CantCancel.HOLD_LIFTED
    return None
