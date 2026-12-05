"""What a stage after Make reads of its own round: the candidate, and the replies to its calls.

Verify and Release each read this round's candidate, and only this round's: Make's line says done,
and its `Made` is in the record. When Make's line says nothing was needed, and no candidate was
made, there's none. Make's line and its candidate that disagree, either way, raise an error by
name. The record holds one `Made` a round: a second one has the first one's key, so it conflicts.

A reply is read only from this round, and only when the module itself replied: a person standing in
for it never counts, since SDS doesn't take anyone's word for a step done by hand (rule 16).

A stage may ask a module's call again when the module itself replied that it couldn't check, up to
`TRIES` tries in a round (rule 21). Each try is a call of its own name, so the record keeps every
try's call and reply (rule 28). The first try keeps the call's name, and `try_name` forms the
others. `tries` works out the latest try's reply and the next try's name from this round's record
alone, so a step run again before a reply gives the same call, and a reply from another round
never counts as a try (rule 27).
"""

from dataclasses import dataclass
from typing import Final

from sds.make.candidate import Candidate
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Made, Outcome, Replied
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Given

# The most tries of one call in one round. HQ picked 3 (p2-s4-ask-again); it isn't a setting, since
# a setting for it would need the instance's wiring.
TRIES: Final = 3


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


def try_name(name: str, number: int) -> str:
    """The name of try `number` of the call named `name`: the first keeps the call's name."""
    if not 1 <= number <= TRIES:
        raise ValueError(f"a try is numbered from 1 to {TRIES}")
    return name if number == 1 else f"{name}, try {number}"


@dataclass(frozen=True)
class Tries:
    """A call's tries in this round. `replied` is the latest try's reply, or None while no try has
    one. `next_name` is the name of the call to give back while no try has a reply, and of the next
    try after that, or None once `TRIES` tries have replies."""

    replied: Replied | None
    next_name: str | None

    def asked_again(self, its_own_couldnt_check: bool) -> str | None:
        """The next try's name, when the latest reply is by the module itself (rule 16), the stage
        reads it as the module's own couldn't check, and a try is left. Otherwise None, and the
        latest reply is the one the stage reads."""
        if self.replied is None or not its_own_couldnt_check or not by_the_module(self.replied):
            return None
        return self.next_name


def tries(given: Given, name: str) -> Tries:
    """The tries in this round of the stage's call named `name`."""
    replied = None
    for number in range(1, TRIES + 1):
        found = _reply(given, try_name(name, number))
        if found is None:
            return Tries(replied, try_name(name, number))
        replied = found
    return Tries(replied, None)


def _reply(given: Given, name: str) -> Replied | None:
    return next(
        (entry for entry in given.replies() if (entry.round, entry.name) == (given.round, name)),
        None,
    )


def by_the_module(replied: Replied) -> bool:
    """Whether the module itself replied: a person standing in for it never counts (rule 16)."""
    return replied.stood_in_for is None and replied.by.kind is ActorKind.MODULE
