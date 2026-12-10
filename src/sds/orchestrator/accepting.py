"""Whether the client may accept or not accept a round of work, read from where it stands (D-132).

Work someone asked for waits at Verify, once Verify has its done or "nothing was needed" line, for
the client's answer for that round (rule 10). This is that wait's one home: `next_move` waits only
when it says the client may answer, and the add-an-acceptance path takes an answer only then.

Work something happened to start is accepted by SDS's check, so the client never answers it, and
that's judged first: finished or stopped work of that kind is never named finished or stopped. A
fact that this needs and that can't be read is couldn't check, never a refusal and never a pass.

Three records SDS can't judge are couldn't check too, each with the message `next_move` refuses it
by (`case_sds_cant_judge`): a stage that holds a candidate reached without a done line at Decide;
Verify's "nothing was needed" after Make made a candidate; and Decide's approval unread. They're
judged once the work waits at Verify in the round, so ended work keeps its name, and before an
answer the round holds.

In a round rebuilt because the default branch moved, work someone asked for is judged by Verify's
line, which says whether the change is the same as the round the client accepted (`rebuilt_change`;
D-136, D-139). The same change is refused by name: SDS's check accepts it, so the client isn't asked
again. A different change, or one that couldn't be compared, is judged by the checks after it, so
the client may answer. A line that doesn't say, or no line, is refused by name. A rebuilt round in
which Make and Verify each needed nothing ends the work (`next_move`); until its ending lines are
written, Verify's line there doesn't say, so the client's answer is refused by that name.
"""

from enum import Enum

from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, REBUILT_CHANGE, Door, RebuiltChange
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage

# The outcomes of Verify's line after which the work waits for the client's answer.
VERIFIED = frozenset({Outcome.DONE, Outcome.NOTHING_NEEDED})
# The stages where the work holds a candidate, so Decide must have its done line.
HOLDS_A_CANDIDATE = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)
# Verify's "nothing was needed" line after Make made a candidate: a record SDS can't judge.
A_CANDIDATE_AND_NOTHING_CHECKED = "Make made a candidate and Verify checked nothing"


def no_done_line_at_decide(stage: Stage) -> str:
    """A stage that holds a candidate, reached without a done line at Decide: a record SDS can't
    judge."""
    return f"{stage.value} was reached without a done line at Decide"


class CantAccept(Enum):
    NOT_ASKED_FOR = "work something happened to start is accepted by SDS's check at Verify"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is cancelled"
    CLOSED = "the Warden closed the work"
    FINISHED = "the work is finished"
    NOT_WAITING = "the work doesn't wait for the client's acceptance"
    NOT_THIS_ROUND = "the work doesn't stand in that round"
    ANSWERED = "the round already holds the client's answer"
    ACCEPTED_AS_THE_SAME_CHANGE = (
        "SDS's check accepted the rebuilt round as the same change as the one the client accepted"
    )
    REBUILT_CHANGE_UNSAID = (
        "the round was rebuilt after the default branch moved, and Verify's line doesn't say "
        "whether the change is the same as the one the client accepted"
    )


def refusal_to_accept(place: Place, round: int | None = None) -> CantAccept | CouldntRead | None:
    """None: the client may answer `round`, or, given none, the round the work stands in."""
    line = place.line if place.stage is Stage.VERIFY else None
    return refusal_once_verified(place, None if line is None else line.outcome, round)


def refusal_once_verified(
    place: Place, verified: Outcome | None, round: int | None = None
) -> CantAccept | CouldntRead | None:
    """As `refusal_to_accept`, with Verify's outcome given apart from the place's line. It's public
    because `next_move` holds that outcome and its place often has no line yet. None means Verify
    has no line."""
    if place.door is None:
        return CouldntRead(DOOR.unread)
    if place.door is not Door.SOMEONE_ASKED:
        return CantAccept.NOT_ASKED_FOR
    ended = _ended(place)
    if ended is not None:
        return ended
    if place.stage is not Stage.VERIFY or verified not in VERIFIED:
        return CantAccept.NOT_WAITING
    if place.round in place.rebuilt_rounds:
        rebuilt = _rebuilt_round(place)
        if rebuilt is not None:
            return rebuilt
    if round is not None and round != place.round:
        return CantAccept.NOT_THIS_ROUND
    case = case_sds_cant_judge(place, verified)
    if case is not None:
        return CouldntRead(case)
    if place.accepted or place.not_accepted is not None:
        return CantAccept.ANSWERED
    return None


def rebuilt_change(place: Place) -> RebuiltChange | None:
    """What Verify's line says of a rebuilt round's change, or None when the place has no Verify
    line, or the line doesn't say it once with a value the contract holds."""
    line = place.line
    if line is None or line.stage is not REBUILT_CHANGE.stage:
        return None
    if line.outcome not in REBUILT_CHANGE.only_when:
        return None
    said = REBUILT_CHANGE.read(line.facts)
    return said if isinstance(said, RebuiltChange) else None


def _rebuilt_round(place: Place) -> CantAccept | None:
    """None when the client may answer a rebuilt round, so far as the change goes."""
    said = rebuilt_change(place)
    if said is None:
        return CantAccept.REBUILT_CHANGE_UNSAID
    if said is RebuiltChange.THE_SAME:
        return CantAccept.ACCEPTED_AS_THE_SAME_CHANGE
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


def case_sds_cant_judge(place: Place, verified: Outcome | None) -> str | None:
    """The message for a record that SDS can't judge, or None. `next_move` refuses each by this
    message, and `refusal_once_verified` gives it as couldn't check. `verified` is read only at
    Verify.

    An unread approval waits for the door: when the door is unread too, the door is named first, by
    `next_move` and by the helper alike.
    """
    if place.stage in HOLDS_A_CANDIDATE and place.decided is not Outcome.DONE:
        return no_done_line_at_decide(place.stage)
    if place.stage is not Stage.VERIFY:
        return None
    if verified is Outcome.NOTHING_NEEDED and place.made is Outcome.DONE:
        return A_CANDIDATE_AND_NOTHING_CHECKED
    if place.door is not None and place.approved_by is None:
        return APPROVED_BY.unread
    return None
