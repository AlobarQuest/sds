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

After the Warden's retry, a stage asks its calls again under new names, so it never reads a reply
to a call made before the retry, and each call has `TRIES` tries of its own. `after_retries` counts
the retries at the stage and round that name no stop: a retry that lifts a stop reruns the step it
stopped (D-153), so it renames nothing. `chain_after_retries` asks a chain of calls again only from
the step whose call a retry names (D-158). `try_of` reads back which try of a call a name is, under
any count of retries, so a pause can pick out one call's tries.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.make.candidate import Candidate
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Outcome, Replied, Retried
from sds.orchestrator.place import retried_here, round_candidate, where_it_stands
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given

# The most tries of one call in one round. HQ picked 3 (p2-s4-ask-again); it isn't a setting, since
# a setting for it would need the instance's wiring.
TRIES: Final = 3

_AFTER: Final = ", after the Warden's retry {}"
_READ: Final = ", read {}"
_TRY: Final = ", try {}"
_READ_AND_TRY: Final = "(?:{})?(?:{})?".format(
    re.escape(_READ).replace(r"\{\}", "(?:[2-9]|[1-9][0-9]+)"),
    re.escape(_TRY).replace(r"\{\}", "([2-9]|[1-9][0-9]+)"),
)
_A_TRY: Final = re.compile(_READ_AND_TRY)
_SUFFIXES: Final = re.compile(
    "(?:{})?{}".format(re.escape(_AFTER).replace(r"\{\}", "[1-9][0-9]*"), _READ_AND_TRY)
)


class MakesLineError(WorkSaysWhyError):
    """Make's line in this round and the record's candidate for it disagree."""

    def __init__(self, work: str, round: int, outcome: Outcome | None, made: bool) -> None:
        said = "not in the record" if outcome is None else outcome.value
        held = "a candidate" if made else "no candidate"
        super().__init__(work, f"Make's line in round {round} is {said}, and it made {held}")


def candidate(given: Given) -> Candidate | None:
    """This round's candidate, or None when Make's line says nothing was needed."""
    made = round_candidate(given.entries, given.round)
    place = where_it_stands(given.work, given.entries)
    outcome = None if place is None else place.made
    if outcome is Outcome.DONE and made is not None:
        return made
    if outcome is Outcome.NOTHING_NEEDED and made is None:
        return None
    raise MakesLineError(given.work, given.round, outcome, made is not None)


def after_retries(given: Given, name: str) -> str:
    """`name` as it's called in this round: itself, or after the Warden's retries at the stage and
    round that name no stop, a name that counts them."""
    return _after(name, len(_retries(given)))


def chain_after_retries(given: Given, steps: Sequence[Sequence[str]]) -> tuple[str, ...]:
    """The name of each call in `steps`, in order, as it's called in this round. A retry that names
    a try of one of a step's calls, or of a later numbered read of it, by the name the call had
    then, asks that step and every step after it again, under names that count the retries up to it;
    the steps before it keep their names, and their kept replies stand."""
    counts = [0] * len(steps)
    for number, retry in enumerate(_retries(given), start=1):
        named = next(
            (
                at
                for at, step in enumerate(steps)
                if any(_names_a_try(retry.call_name, _after(name, counts[at])) for name in step)
            ),
            None,
        )
        if named is not None:
            counts[named:] = [number] * (len(steps) - named)
    return tuple(
        _after(name, count) for step, count in zip(steps, counts, strict=True) for name in step
    )


def retry_count(given: Given) -> int:
    """How many of the Warden's retries at the given stage and round name no stop. Make numbers
    its launch from it (D-165)."""
    return len(_retries(given))


def _retries(given: Given) -> tuple[Retried, ...]:
    """The Warden's retries at the given stage and round that name no stop."""
    found = retried_here(given.entries, given.stage, given.round)
    return tuple(retry for retry in found if not retry.names_a_stop)


def _after(name: str, retries: int) -> str:
    return name if retries == 0 else name + _AFTER.format(retries)


def _names_a_try(called: str, name: str) -> bool:
    """Whether `called` is a try of the call named `name`, or of a later numbered read of it."""
    return called.startswith(name) and _A_TRY.fullmatch(called, len(name)) is not None


def numbered(name: str, number: int) -> str:
    """Read `number` of the read named `name`: the first keeps the read's name, and each later one
    counts."""
    return name if number == 1 else name + _READ.format(number)


def try_name(name: str, number: int) -> str:
    """The name of try `number` of the call named `name`: the first keeps the call's name."""
    if not 1 <= number <= TRIES:
        raise ValueError(f"a try is numbered from 1 to {TRIES}")
    return name if number == 1 else name + _TRY.format(number)


def try_of(name: str, call: str) -> int | None:
    """The number of the try that `name` names of the call named `call`, after any count of the
    Warden's retries and at any numbered read (`after_retries`, `numbered`, `try_name`), or None
    when it names no try of that call."""
    if not name.startswith(call):
        return None
    matched = _SUFFIXES.fullmatch(name, len(call))
    if matched is None:
        return None
    number = int(matched[1] or 1)
    return number if number <= TRIES else None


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
