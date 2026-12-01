"""The kind of work, said as facts on two stage lines: the one home of their names and values.

Intake's line says which door the work came in by. Decide's line, when it's done, says what approved
the work: rule 31's kind of approval.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from sds.orchestrator.entries import ENDS_A_STAGE, Outcome
from sds.orchestrator.stages import Stage


class Door(Enum):
    SOMEONE_ASKED = "someone asked"
    SOMETHING_HAPPENED = "something happened"


class Approval(Enum):
    THE_CLIENT = "the client"
    A_DIRECTIVE = "a directive"
    A_HOUSE_RULE = "a house rule"


@dataclass(frozen=True)
class KindFact:
    """A fact one stage says, with the values it can have. `only_when` is the outcome it needs."""

    name: str
    stage: Stage
    values: type[Door] | type[Approval]
    only_when: frozenset[Outcome]

    def said(self, value: Door | Approval) -> tuple[str, str]:
        if not isinstance(value, self.values):
            raise ValueError(f"{self.name} can't be {value!r}")
        return (self.name, value.value)

    def read(self, facts: Sequence[tuple[str, str]]) -> Door | Approval | None:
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
            return [f"{self.name} is said only when {self.stage.value} is done"]
        if len(values) > 1:
            return [f"it said {self.name} more than once"]
        if self.read(facts) is None:
            return [f"{self.name} can't be {values[0]!r}"]
        return []


DOOR = KindFact("door", Stage.INTAKE, Door, ENDS_A_STAGE)
APPROVED_BY = KindFact("approved by", Stage.DECIDE, Approval, frozenset({Outcome.DONE}))
KIND_FACTS = (DOOR, APPROVED_BY)


def kind_fact_problems(
    stage: Stage, outcome: Outcome, facts: Sequence[tuple[str, str]]
) -> tuple[str, ...]:
    return tuple(problem for fact in KIND_FACTS for problem in fact.problems(stage, outcome, facts))
