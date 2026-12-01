"""What happens next, from where the work stands and the outcome alone.

When Decide says nothing was needed, the work changes nothing (rule 6). No later stage runs: each
gets a "nothing was needed" line, and the work finishes, with no acceptance (D-97).

Work someone asked for waits at Verify for the client's acceptance, whatever approved it (rule 10).
Work that something happened to start, that a directive or a house rule approved, is accepted by
SDS's check at Verify.

A case the model doesn't state is refused by name.
"""

from dataclasses import dataclass

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, ORDER, Stage, following

AFTER_DECIDE = ORDER[ORDER.index(Stage.DECIDE) + 1 :]
HOLDS_A_CANDIDATE = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)


class UnstatedCaseError(Exception):
    """The model doesn't say what happens next. The message names the case."""


@dataclass(frozen=True)
class MoveTo:
    """`accounts_for` are stages that don't run in this round. Each gets a "nothing was needed"
    line before the move, and that includes `stage` when it's one of them.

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
    if stage in HOLDS_A_CANDIDATE and place.decided is not Outcome.DONE:
        raise UnstatedCaseError(f"{stage.value} was reached without a done line at Decide")
    if stage is Stage.DECIDE and outcome is Outcome.NOTHING_NEEDED:
        return MoveTo(LAST, place.round, accounts_for=AFTER_DECIDE)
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
    """Work someone asked for is accepted by the client, whatever approved it. Work something
    happened to start, that a directive or a house rule approved, by SDS's check (rule 10)."""
    door, approval = place.door, place.approved_by
    if door is None:
        raise UnstatedCaseError(f"Intake's {DOOR.name} couldn't be read")
    if approval is None:
        raise UnstatedCaseError(f"Decide's {APPROVED_BY.name} couldn't be read")
    if door is Door.SOMEONE_ASKED:
        return False
    if approval in (Approval.A_DIRECTIVE, Approval.A_HOUSE_RULE):
        return True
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
