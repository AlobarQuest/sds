"""What happens next, from where the work stands and the outcome alone.

When Decide says nothing was needed, the work changes nothing (rule 6). No later stage runs: each
gets a "nothing was needed" line, and the work finishes, with no acceptance (D-97).

Work someone asked for waits at Verify for the client's acceptance, whatever approved it (rule 10).
It waits only when `sds.orchestrator.accepting` says the client may answer; any other case there is
refused by name.
Work that something happened to start is accepted by SDS's check at Verify, whatever approved it:
a directive, a house rule, or the client at Decide. The record names that acceptance as a
machine's (rule 31).

When Verify's failed line says the proposal is out of date, the work ends with no further round and
no alert: Release and Watch and report each get a "nothing was needed" line (D-124).

When the client doesn't accept the result of a round of work they asked for, the work ends as a
refusal ends it, with no further round and no alert: Release and Watch and report each get a
"nothing was needed" line that says the client didn't accept that round (D-132). Work something
happened to start never reads it, since SDS's check is its acceptance.

A case the model doesn't state is refused by name, and so is a door or an approval that couldn't be
read.
"""

from dataclasses import dataclass

from sds.orchestrator.accepting import CantAccept, refusal_once_verified
from sds.orchestrator.budget import Budget
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, WHY_THE_WORK_ENDS, Door, WhyTheWorkEnds
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, ORDER, Stage, following

AFTER_DECIDE = ORDER[ORDER.index(Stage.DECIDE) + 1 :]
AFTER_VERIFY = ORDER[ORDER.index(Stage.VERIFY) + 1 :]
HOLDS_A_CANDIDATE = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)


class UnstatedCaseError(Exception):
    """The model doesn't say what happens next. The message names the case."""


@dataclass(frozen=True)
class MoveTo:
    """`accounts_for` are stages that don't run in this round. Each gets a "nothing was needed"
    line before the move, and that includes `stage` when it's one of them.

    `accepted_by_check` is work something happened to start, going to Release: SDS's check at Verify
    is its acceptance.

    `because` is the fixed cause the "nothing was needed" lines say, when the stage's outcome isn't
    it. It holds no text from outside SDS.
    """

    stage: Stage
    round: int
    accounts_for: tuple[Stage, ...] = ()
    accepted_by_check: bool = False
    because: str | None = None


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
    if _sds_check_accepts(place):
        return MoveTo(Stage.RELEASE, place.round, accepted_by_check=True)
    if place.not_accepted is not None:
        because = f"the client didn't accept round {place.round}"
        return MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY, because=because)
    if place.accepted:
        return MoveTo(Stage.RELEASE, place.round)
    why = refusal_once_verified(place, outcome)
    if why is None:
        return Wait("Release waits for the client's acceptance")
    raise UnstatedCaseError(f"Verify has its line, and {_reason(why)}")


def _reason(why: CantAccept | CouldntRead) -> str:
    return why.value if isinstance(why, CantAccept) else why.reason


def _sds_check_accepts(place: Place) -> bool:
    """Work someone asked for is accepted by the client. Work something happened to start is
    accepted by SDS's check (rule 10). Only the door decides, but what approved the work must
    still be read."""
    door, approval = place.door, place.approved_by
    if door is None:
        raise UnstatedCaseError(f"Intake's {DOOR.name} couldn't be read")
    if approval is None:
        raise UnstatedCaseError(f"Decide's {APPROVED_BY.name} couldn't be read")
    return door is Door.SOMETHING_HAPPENED


def _after_a_failure(place: Place, budget: Budget) -> Next:
    """A failed round is an entry at Make and at Verify. A Verify line that says the proposal is
    out of date ends the work, whatever the budget says (D-124)."""
    if place.stage is Stage.MAKE:
        return _next_round(place, budget, (Stage.VERIFY,))
    if place.stage is Stage.VERIFY and _out_of_date(place):
        return MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY)
    if place.stage is Stage.VERIFY:
        return _next_round(place, budget, ())
    raise UnstatedCaseError(f"{place.stage.value} failed")


def _out_of_date(place: Place) -> bool:
    if place.line is None:
        return False
    return WHY_THE_WORK_ENDS.read(place.line.facts) is WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE


def _next_round(place: Place, budget: Budget, accounts_for: tuple[Stage, ...]) -> Next:
    refused = budget.refuses_a_round(place)
    if refused is not None:
        return Stop(refused, accounts_for)
    return MoveTo(Stage.MAKE, place.round + 1, accounts_for)
