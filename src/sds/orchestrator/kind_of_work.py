"""The facts the conveyor reads from stage lines: the one home of their names and values.

Intake's line says which door the work came in by. While SDS doesn't take change requests
(`sds.intake.change_requests`), Intake's "nothing was needed" line for a client's request says so
too, and the work ends; so does Propose's or Make's, for a request that was past Intake already.
Propose's "nothing was needed" line, when the
dependency update is past the client's version limit (D-137) or is held (D-156), says which, and the
work ends. Propose's done line, when house rule 7's patch is past the client's version limit, says
the client is told: the limit doesn't stop the patch, and the record tells the client it went past
it (HQ's call, 2026-12-16); for a rotation of an exposed secret, it says the client is told of the
exposure (rule 24). Decide's line, when it's done, says what approved the work: rule 31's
kind of approval. Make's "nothing was needed" line, when the install changed nothing and the
dependency was already at the approved version, says so, and the work ends quietly at Make: Verify
and Release each get a "nothing was needed" line, and there's no alert (D-165). Verify's line, when
it failed because the proposal is out of date, says so, and the work ends (D-124). Verify's line,
when it's done in a rebuilt round of asked-for work, says whether the change is the same as the
round the client accepted, different, or couldn't be compared (D-136, D-139). Release's line, when
it failed because the default branch moved after Verify, says so, and the work goes round again: a
branch move doesn't end the work. Release's line, when a rotation's check after the switch didn't
pass and the old value is back, says so, and the work goes round again under rule 37's budget.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from sds.intake.change_requests import WHY_REFUSED
from sds.orchestrator.entries import ENDS_A_STAGE, Outcome
from sds.orchestrator.stages import Stage


class Door(Enum):
    SOMEONE_ASKED = "someone asked"
    SOMETHING_HAPPENED = "something happened"


class Approval(Enum):
    THE_CLIENT = "the client"
    A_DIRECTIVE = "a directive"
    A_HOUSE_RULE = "a house rule"


class WhyIntakeEndsTheWork(Enum):
    CHANGE_REQUESTS_ARE_REFUSED = WHY_REFUSED


class WhyProposeEndsTheWork(Enum):
    THE_CLIENTS_VERSION_LIMIT = "the client's version limit stops it"
    THE_UPDATE_IS_HELD = "the update is held"
    CHANGE_REQUESTS_ARE_REFUSED = WHY_REFUSED


class TheClientIsTold(Enum):
    PAST_THE_VERSION_LIMIT = "the patch is past the client's version limit"
    THE_SECRET_IS_EXPOSED = "the secret is exposed, and it's rotated at once"


class WhyTheWorkEnds(Enum):
    THE_PROPOSAL_IS_OUT_OF_DATE = "the proposal is out of date"


class RebuiltChange(Enum):
    THE_SAME = "the same as the accepted round's"
    DIFFERENT = "different from the accepted round's"
    COULDNT_BE_COMPARED = "couldn't be compared"


class WhyMakeEndsTheWork(Enum):
    ALREADY_AT_THE_APPROVED_VERSION = "the dependency was already at the approved version"
    CHANGE_REQUESTS_ARE_REFUSED = WHY_REFUSED


class WhyReleaseFailed(Enum):
    THE_DEFAULT_BRANCH_MOVED = "the default branch moved"
    THE_OLD_VALUE_IS_BACK = "a check after the switch didn't pass, and the old value is back"


type FactValue = (
    Door
    | Approval
    | WhyIntakeEndsTheWork
    | WhyProposeEndsTheWork
    | TheClientIsTold
    | WhyMakeEndsTheWork
    | WhyTheWorkEnds
    | RebuiltChange
    | WhyReleaseFailed
)
type FactValues = (
    type[Door]
    | type[Approval]
    | type[WhyIntakeEndsTheWork]
    | type[WhyProposeEndsTheWork]
    | type[TheClientIsTold]
    | type[WhyMakeEndsTheWork]
    | type[WhyTheWorkEnds]
    | type[RebuiltChange]
    | type[WhyReleaseFailed]
)

# How a problem names each outcome a fact is said with, after the stage's name.
_SAID_WITH = {
    Outcome.DONE: "is done",
    Outcome.NOTHING_NEEDED: "needed nothing",
    Outcome.FAILED: "failed",
}


@dataclass(frozen=True)
class KindFact:
    """A fact one stage says, with the values it can have. `only_when` is the outcome it needs."""

    name: str
    stage: Stage
    values: FactValues
    only_when: frozenset[Outcome]

    @property
    def unread(self) -> str:
        """What a stage says when it needs this fact and it couldn't be read."""
        return f"{self.stage.value}'s {self.name} couldn't be read"

    def said(self, value: FactValue) -> tuple[str, str]:
        if not isinstance(value, self.values):
            raise ValueError(f"{self.name} can't be {value!r}")
        return (self.name, value.value)

    def read(self, facts: Sequence[tuple[str, str]]) -> FactValue | None:
        """None when the fact is missing, is said twice, or has a value the contract lacks."""
        values = [value for name, value in facts if name == self.name]
        if len(values) != 1:
            return None
        known = {member.value: member for member in self.values}
        return known.get(values[0])

    def problems(
        self, stage: Stage, outcome: Outcome, facts: Sequence[tuple[str, str]]
    ) -> list[str]:
        values = [value for name, value in facts if name == self.name]
        if not values:
            return []
        if stage is not self.stage:
            return [f"{stage.value} can't say {self.name}; only {self.stage.value} does"]
        if outcome not in self.only_when:
            return [f"{self.name} is said only when {self.stage.value} {self._said_with()}"]
        if len(values) > 1:
            return [f"it said {self.name} more than once"]
        if self.read(facts) is None:
            return [f"{self.name} can't be {values[0]!r}"]
        return []

    def _said_with(self) -> str:
        """The outcomes in `only_when`, in `Outcome`'s order, so the text is the same every run."""
        said = [_SAID_WITH[outcome] for outcome in Outcome if outcome in self.only_when]
        if len(said) == 1:
            return said[0]
        return f"{', '.join(said[:-1])}, or {said[-1]}"


DOOR = KindFact("door", Stage.INTAKE, Door, ENDS_A_STAGE)
WHY_INTAKE_ENDS_THE_WORK = KindFact(
    "why Intake ends the work",
    Stage.INTAKE,
    WhyIntakeEndsTheWork,
    frozenset({Outcome.NOTHING_NEEDED}),
)
APPROVED_BY = KindFact("approved by", Stage.DECIDE, Approval, frozenset({Outcome.DONE}))
WHY_PROPOSE_ENDS_THE_WORK = KindFact(
    "why Propose ends the work",
    Stage.PROPOSE,
    WhyProposeEndsTheWork,
    frozenset({Outcome.NOTHING_NEEDED}),
)
THE_CLIENT_IS_TOLD = KindFact(
    "the client is told", Stage.PROPOSE, TheClientIsTold, frozenset({Outcome.DONE})
)
WHY_MAKE_ENDS_THE_WORK = KindFact(
    "why Make ends the work",
    Stage.MAKE,
    WhyMakeEndsTheWork,
    frozenset({Outcome.NOTHING_NEEDED}),
)
WHY_THE_WORK_ENDS = KindFact(
    "why the work ends", Stage.VERIFY, WhyTheWorkEnds, frozenset({Outcome.FAILED})
)
REBUILT_CHANGE = KindFact("rebuilt change", Stage.VERIFY, RebuiltChange, frozenset({Outcome.DONE}))
WHY_RELEASE_FAILED = KindFact(
    "why Release failed", Stage.RELEASE, WhyReleaseFailed, frozenset({Outcome.FAILED})
)
KIND_FACTS = (
    DOOR,
    WHY_INTAKE_ENDS_THE_WORK,
    APPROVED_BY,
    WHY_PROPOSE_ENDS_THE_WORK,
    THE_CLIENT_IS_TOLD,
    WHY_MAKE_ENDS_THE_WORK,
    WHY_THE_WORK_ENDS,
    REBUILT_CHANGE,
    WHY_RELEASE_FAILED,
)


def kind_fact_problems(
    stage: Stage, outcome: Outcome, facts: Sequence[tuple[str, str]]
) -> tuple[str, ...]:
    return tuple(problem for fact in KIND_FACTS for problem in fact.problems(stage, outcome, facts))
