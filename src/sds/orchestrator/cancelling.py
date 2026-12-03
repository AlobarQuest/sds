"""Who may cancel a work, read from where it stands and nothing else (D-109).

The client may cancel their own work until Release starts: work they asked for, or work they or a
directive approved at Decide. Work a house rule approved isn't theirs to cancel (rule 8). Work that
something happened to start, with no approval at Decide, isn't stated by the model: it's refused by
name as a case the model doesn't settle. A fact that this needs and that can't be read is couldn't
check, never a refusal and never a pass.
"""

from dataclasses import dataclass
from enum import Enum

from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import Place

THE_CLIENTS = frozenset({Approval.THE_CLIENT, Approval.A_DIRECTIVE})


class CantCancel(Enum):
    FINISHED = "the work is finished"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is already cancelled"
    RELEASE_STARTED = "the work's Release has started"
    A_HOUSE_RULE = "a house rule approved the work, so it isn't the client's to cancel"
    NOT_SETTLED = (
        "the model doesn't say whether work that something happened to start, with no approval "
        "at Decide, is the client's to cancel"
    )


@dataclass(frozen=True)
class CouldntRead:
    reason: str


def refusal_to_cancel(place: Place) -> CantCancel | CouldntRead | None:
    """None: the client may cancel the work. A house rule is checked before what allows a cancel,
    so work someone asked for that a house rule approved is refused."""
    if place.cancelled is not None:
        return CantCancel.CANCELLED
    if place.stopped is not None:
        return CantCancel.STOPPED
    if place.finished:
        return CantCancel.FINISHED
    if place.release_started:
        return CantCancel.RELEASE_STARTED
    if place.decided in APPROVED_BY.only_when and place.approved_by is None:
        return CouldntRead(f"Decide's {APPROVED_BY.name} couldn't be read")
    if place.approved_by is Approval.A_HOUSE_RULE:
        return CantCancel.A_HOUSE_RULE
    if place.approved_by in THE_CLIENTS:
        return None
    if place.door is None:
        return CouldntRead(f"Intake's {DOOR.name} couldn't be read")
    if place.door is Door.SOMEONE_ASKED:
        return None
    return CantCancel.NOT_SETTLED
