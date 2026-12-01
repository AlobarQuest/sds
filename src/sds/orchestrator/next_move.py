"""What happens next, from where the work stands and the outcome alone.

A case the model doesn't state is refused by name.
"""

from dataclasses import dataclass

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, Stage, following


class UnstatedCaseError(Exception):
    """The model doesn't say what happens next. The message names the case."""


@dataclass(frozen=True)
class MoveTo:
    """`accounts_for` are stages the work doesn't go to in this round. Each still gets a line.

    `accepted_by_check` is covered work going to Release: SDS's check at Verify is its acceptance.
    """

    stage: Stage
    round: int
    accounts_for: tuple[Stage, ...] = ()
    accepted_by_check: bool = False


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
    if _is_covered(place):
        return MoveTo(Stage.RELEASE, place.round, accepted_by_check=True)
    if not place.accepted:
        return Wait("Release waits for the client's acceptance")
    return MoveTo(Stage.RELEASE, place.round)


def _is_covered(place: Place) -> bool:
    """Covered work is accepted by SDS's check; work someone asked for, by the client (rule 10)."""
    door, approval = place.door, place.approved_by
    if door is None:
        raise UnstatedCaseError(f"Intake's {DOOR.name} couldn't be read")
    if place.decided is Outcome.NOTHING_NEEDED:
        raise UnstatedCaseError(
            "the model doesn't say what accepts work that Decide needed nothing for"
        )
    if approval is None:
        raise UnstatedCaseError(f"Decide's {APPROVED_BY.name} couldn't be read")
    if door is Door.SOMEONE_ASKED and approval is Approval.THE_CLIENT:
        return False
    covering = (Approval.A_DIRECTIVE, Approval.A_HOUSE_RULE)
    if door is Door.SOMETHING_HAPPENED and approval in covering:
        return True
    if door is Door.SOMEONE_ASKED:
        raise UnstatedCaseError(f"someone asked for the work, and {approval.value} approved it")
    raise UnstatedCaseError(
        f"the work came in because something happened, and {approval.value} approved it"
    )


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
