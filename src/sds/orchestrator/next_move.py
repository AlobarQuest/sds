"""What happens next, from where the work stands and the outcome alone.

A case the model doesn't state is refused by name.
"""

from dataclasses import dataclass

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, Stage, following


class UnstatedCaseError(Exception):
    """The model doesn't say what happens next. The message names the case."""


@dataclass(frozen=True)
class MoveTo:
    """`accounts_for` are stages the work doesn't go to in this round. Each still gets a line."""

    stage: Stage
    round: int
    accounts_for: tuple[Stage, ...] = ()


@dataclass(frozen=True)
class Wait:
    reason: str


@dataclass(frozen=True)
class Stop:
    reason: str
    accounts_for: tuple[Stage, ...] = ()


@dataclass(frozen=True)
class Finish:
    pass


Next = MoveTo | Wait | Stop | Finish


def next_move(place: Place, outcome: Outcome, budget: Budget) -> Next:
    if outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED):
        return _forward(place, outcome)
    if outcome is Outcome.FAILED:
        return _after_a_failure(place, budget)
    raise UnstatedCaseError(f"{place.stage.value} gave back {outcome}, which doesn't end it")


def _forward(place: Place, outcome: Outcome) -> Next:
    stage = place.stage
    if outcome is Outcome.DONE and stage in (Stage.MAKE, Stage.RELEASE):
        if place.decided is not Outcome.DONE:
            raise UnstatedCaseError(f"{stage.value} was done and Decide decided nothing")
    if stage is LAST:
        return Finish()
    if stage is not Stage.VERIFY:
        return MoveTo(following(stage), place.round)
    if outcome is Outcome.NOTHING_NEEDED and place.made is Outcome.DONE:
        raise UnstatedCaseError("Make made a candidate and Verify checked nothing")
    if not place.accepted:
        return Wait("Release waits for acceptance")
    return MoveTo(Stage.RELEASE, place.round)


def _after_a_failure(place: Place, budget: Budget) -> Next:
    """A failed round is an entry at Make and at Verify."""
    if place.stage is Stage.MAKE:
        return _next_round(place, budget, (Stage.VERIFY,))
    if place.stage is Stage.VERIFY:
        return _next_round(place, budget, ())
    raise UnstatedCaseError(f"{place.stage.value} failed")


def _next_round(place: Place, budget: Budget, accounts_for: tuple[Stage, ...]) -> Next:
    refused = budget.refuses_a_round(place)
    if refused is not None:
        return Stop(refused, accounts_for)
    return MoveTo(Stage.MAKE, place.round + 1, accounts_for)
