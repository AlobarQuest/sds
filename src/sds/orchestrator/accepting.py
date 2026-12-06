"""Whether the client may accept or not accept a round of work, read from where it stands (D-132).

Work someone asked for waits at Verify, once Verify has its done or "nothing was needed" line, for
the client's answer for that round (rule 10). This is that wait's one home: `next_move` waits only
when it says the client may answer, and the add-an-acceptance path takes an answer only then.

Work something happened to start is accepted by SDS's check, so the client never answers it, and
that's judged first: finished or stopped work of that kind is never named finished or stopped. A
fact that this needs and that can't be read is couldn't check, never a refusal and never a pass.
"""

from enum import Enum

from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage

# The outcomes of Verify's line after which the work waits for the client's answer.
VERIFIED = frozenset({Outcome.DONE, Outcome.NOTHING_NEEDED})


class CantAccept(Enum):
    NOT_ASKED_FOR = "work something happened to start is accepted by SDS's check at Verify"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is cancelled"
    CLOSED = "the Warden closed the work"
    FINISHED = "the work is finished"
    NOT_WAITING = "the work doesn't wait for the client's acceptance"
    NOT_THIS_ROUND = "the work doesn't stand in that round"
    ANSWERED = "the round already holds the client's answer"


def refusal_to_accept(place: Place, round: int | None = None) -> CantAccept | CouldntRead | None:
    """None: the client may answer `round`, or, given none, the round the work stands in."""
    line = place.line if place.stage is Stage.VERIFY else None
    return refusal_once_verified(place, None if line is None else line.outcome, round)


def refusal_once_verified(
    place: Place, verified: Outcome | None, round: int | None = None
) -> CantAccept | CouldntRead | None:
    """As `refusal_to_accept`, with Verify's outcome given apart from the place's line: `next_move`
    holds it. None means Verify has no line."""
    if place.door is None:
        return CouldntRead(f"Intake's {DOOR.name} couldn't be read")
    if place.door is not Door.SOMEONE_ASKED:
        return CantAccept.NOT_ASKED_FOR
    ended = _ended(place)
    if ended is not None:
        return ended
    if place.stage is not Stage.VERIFY or verified not in VERIFIED:
        return CantAccept.NOT_WAITING
    if round is not None and round != place.round:
        return CantAccept.NOT_THIS_ROUND
    if place.accepted or place.not_accepted is not None:
        return CantAccept.ANSWERED
    return None


def _ended(place: Place) -> CantAccept | None:
    if place.stopped is not None:
        return CantAccept.STOPPED
    if place.cancelled is not None:
        return CantAccept.CANCELLED
    if place.closed is not None:
        return CantAccept.CLOSED
    if place.finished:
        return CantAccept.FINISHED
    return None
