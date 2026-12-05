"""What a stage after Make reads of its own round: the candidate, and the replies to its calls.

Verify and Release each read this round's candidate, and only this round's: Make's line says done,
and its `Made` is in the record. When Make's line says nothing was needed, and no candidate was
made, there's none. Make's line and its candidate that disagree, either way, raise an error by
name. The record holds one `Made` a round: a second one has the first one's key, so it conflicts.

A reply is read only from this round, and only when the module itself replied: a person standing in
for it never counts, since SDS doesn't take anyone's word for a step done by hand (rule 16).
"""

from sds.make.candidate import Candidate
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Made, Outcome, Replied
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Given


class MakesLineError(Exception):
    """Make's line in this round and the record's candidate for it disagree."""

    def __init__(self, work: str, round: int, outcome: Outcome | None, made: bool) -> None:
        said = "not in the record" if outcome is None else outcome.value
        held = "a candidate" if made else "no candidate"
        super().__init__(f"{work}: Make's line in round {round} is {said}, and it made {held}")


def candidate(given: Given) -> Candidate | None:
    """This round's candidate, or None when Make's line says nothing was needed."""
    made = next(
        (
            entry
            for entry in given.entries
            if isinstance(entry, Made) and entry.round == given.round
        ),
        None,
    )
    place = where_it_stands(given.work, given.entries)
    outcome = None if place is None else place.made
    if outcome is Outcome.DONE and made is not None:
        return made.candidate
    if outcome is Outcome.NOTHING_NEEDED and made is None:
        return None
    raise MakesLineError(given.work, given.round, outcome, made is not None)


def reply(given: Given, name: str) -> Replied | None:
    """This round's reply to the stage's call named `name`, if it's in the record."""
    return next(
        (entry for entry in given.replies() if (entry.round, entry.name) == (given.round, name)),
        None,
    )


def by_the_module(replied: Replied) -> bool:
    """Whether the module itself replied: a person standing in for it never counts (rule 16)."""
    return replied.stood_in_for is None and replied.by.kind is ActorKind.MODULE
