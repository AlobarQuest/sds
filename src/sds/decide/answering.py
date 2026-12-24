"""Which work the client may answer, read from the work's record and from nothing else.

The client answers a proposal version while the work stands at Decide with no line there yet. For
work they asked for, they may answer before Decide asks them. For work that came in because
something happened, the module that reported the fact wrote the version, and the client may answer
it only once the round the work came to Decide in holds Decide's call asking them to (HQ decision
D-118). An answer is judged by the entries before it, so one kept before that call has no effect,
and so does one kept after the round's version expired unanswered (rule 21): it's no approval.
A fact that this needs and that can't be read is couldn't check, never a refusal and never a pass.
"""

from collections.abc import Sequence
from enum import Enum

from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Answered, Called, Entry, Expired, Moved, Proposed
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import Place, asks_the_client_at_decide, where_it_stands
from sds.orchestrator.stages import Stage


class CantAnswer(Enum):
    NOT_ASKED = "Decide hasn't asked the client to answer"
    NOT_AT_DECIDE = "the work doesn't stand at Decide"
    DECIDED = "Decide already has its line"
    EXPIRED = "the proposal version expired unanswered"
    FINISHED = "the work is finished"
    STOPPED = "the work is stopped"
    CANCELLED = "the work is cancelled"
    NO_SUCH_VERSION = "no proposal version has its number"
    ANSWERED = "the version already holds an answer"


def version_to_answer(
    place: Place, entries: Sequence[Entry], number: int
) -> Proposed | CantAnswer | CouldntRead:
    """The stored proposal version with this number, in the round the work came to Decide in."""
    if place.door is None:
        return CouldntRead(DOOR.unread)
    round = decide_round(entries)
    if round is None:
        return CantAnswer.NOT_AT_DECIDE
    for entry in entries:
        if type(entry) is Proposed and (entry.round, entry.number) == (round, number):
            return entry
    return CantAnswer.NO_SUCH_VERSION


def decide_round(entries: Sequence[Entry]) -> int | None:
    """The round the work last came to Decide in. None: it hasn't."""
    rounds = [
        entry.round for entry in entries if isinstance(entry, Moved) and entry.stage is Stage.DECIDE
    ]
    return rounds[-1] if rounds else None


def refusal_to_answer(
    place: Place | None, entries: Sequence[Entry], round: int
) -> CantAnswer | None:
    """None: the work stands at Decide in `round`, with no line there yet and no expiry, and when it
    came in because something happened, `entries` hold Decide's call to the client in `round`. So
    it may be answered. Work the Warden closed at Decide ended there, so it's finished."""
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
    if place.closed is not None:
        return CantAnswer.FINISHED
    if any(isinstance(entry, Expired) and entry.round == round for entry in entries):
        return CantAnswer.EXPIRED
    if place.line is not None:
        return CantAnswer.DECIDED
    if place.door is not Door.SOMEONE_ASKED and not _asked(entries, round):
        return CantAnswer.NOT_ASKED
    return None


def refusal_to_answer_version(
    place: Place | None, entries: Sequence[Entry], version: Proposed
) -> CantAnswer | CouldntRead | None:
    """None: the client may answer `version`, a stored proposal version among `entries`, now.

    `version_to_answer` says which version the client may answer by its number, and
    `refusal_to_answer` whether the work may be answered. A version that isn't in the round the
    work came to Decide in doesn't stand at Decide. A version that `entries` hold an answer to, with
    or without standing, can't be answered again: the record refuses a different one under its key.
    """
    if place is None:
        return CantAnswer.NOT_AT_DECIDE
    found = version_to_answer(place, entries, version.number)
    if isinstance(found, CouldntRead):
        return found
    if found != version:
        return CantAnswer.NOT_AT_DECIDE
    why = refusal_to_answer(place, entries, version.round)
    if why is None and _holds_an_answer(entries, version):
        return CantAnswer.ANSWERED
    return why


def _holds_an_answer(entries: Sequence[Entry], version: Proposed) -> bool:
    """Whether `entries` hold an answer to `version`: one with its work, round, and number."""
    return any(
        isinstance(entry, Answered)
        and (entry.work, entry.round, entry.number) == (version.work, version.round, version.number)
        for entry in entries
    )


def _asked(entries: Sequence[Entry], round: int) -> bool:
    """Whether `entries` hold Decide's call asking the client to answer, in `round`."""
    return any(
        isinstance(entry, Called) and entry.round == round and asks_the_client_at_decide(entry)
        for entry in entries
    )


def standing_of(entries: Sequence[Entry], answer: Answered) -> Answered | CantAnswer | None:
    """What the record makes of `answer`, from the entries it holds.

    The kept answer under its key, when the record held the work at Decide with no line before it,
    and, for work that came in because something happened, Decide's call to the client; the refusal
    that the entries before it give, when it didn't. None: no answer is kept under its key, and the
    work may be answered. The kept answer may be another one.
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
    why = refusal_to_answer(where_it_stands(answer.work, before), before, answer.round)
    if kept is None or why is not None:
        return why
    return kept[1]
