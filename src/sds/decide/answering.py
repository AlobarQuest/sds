"""Which work the client may answer, read from the work's record and from nothing else.

The client answers a proposal version of work they asked for, while the work stands at Decide with
no line there yet. Work that came in because something happened has no proposal version (HQ
decision D-118 is open), so there's nothing to answer. A fact that this needs and that can't be read
is couldn't check, never a refusal and never a pass.
"""

from collections.abc import Sequence
from enum import Enum

from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Answered, Entry, Moved, Proposed
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stages import Stage


class CantAnswer(Enum):
    SOMETHING_HAPPENED = (
        "work that came in because something happened has no proposal version to answer"
    )
    NOT_AT_DECIDE = "the work doesn't stand at Decide"
    DECIDED = "Decide already has its line"
    FINISHED = "the work is finished"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is cancelled"
    NO_SUCH_VERSION = "no proposal version has its number"


def version_to_answer(
    place: Place, entries: Sequence[Entry], number: int
) -> Proposed | CantAnswer | CouldntRead:
    """The stored proposal version with this number, in the round the work came to Decide in."""
    door = door_refusal(place)
    if door is not None:
        return door
    round = decide_round(entries)
    if round is None:
        return CantAnswer.NOT_AT_DECIDE
    for entry in entries:
        if type(entry) is Proposed and (entry.round, entry.number) == (round, number):
            return entry
    return CantAnswer.NO_SUCH_VERSION


def door_refusal(place: Place) -> CantAnswer | CouldntRead | None:
    """None: the work came in because someone asked, so it has a proposal version to answer."""
    if place.door is None:
        return CouldntRead(f"Intake's {DOOR.name} couldn't be read")
    if place.door is not Door.SOMEONE_ASKED:
        return CantAnswer.SOMETHING_HAPPENED
    return None


def decide_round(entries: Sequence[Entry]) -> int | None:
    """The round the work last came to Decide in. None: it hasn't."""
    rounds = [
        entry.round for entry in entries if isinstance(entry, Moved) and entry.stage is Stage.DECIDE
    ]
    return rounds[-1] if rounds else None


def refusal_to_answer(place: Place | None, round: int) -> CantAnswer | None:
    """None: the work stands at Decide in `round`, with no line there yet, so it may be answered."""
    if place is None:
        return CantAnswer.NOT_AT_DECIDE
    if place.stopped is not None:
        return CantAnswer.STOPPED
    if place.cancelled is not None:
        return CantAnswer.CANCELLED
    if place.finished:
        return CantAnswer.FINISHED
    if (place.stage, place.round) != (Stage.DECIDE, round):
        return CantAnswer.NOT_AT_DECIDE
    if place.line is not None:
        return CantAnswer.DECIDED
    return None


def standing_of(entries: Sequence[Entry], answer: Answered) -> Answered | CantAnswer | None:
    """What the record makes of `answer`, from the entries it holds.

    The kept answer under its key, when the record held the work at Decide with no line before it;
    the refusal that the entries before it give, when it didn't. None: no answer is kept under its
    key, and the work may be answered. The kept answer may be another one.
    """
    kept = next(
        (
            (number, entry)
            for number, entry in enumerate(entries)
            if isinstance(entry, Answered) and entry.key == answer.key
        ),
        None,
    )
    before = entries if kept is None else entries[: kept[0]]
    why = refusal_to_answer(where_it_stands(answer.work, before), answer.round)
    if kept is None or why is not None:
        return why
    return kept[1]
