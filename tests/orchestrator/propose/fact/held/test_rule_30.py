"""Rule 30 for the hold check at Propose: a dependency's name and its versions came from outside
SDS, so no reason or line repeats one, whether the update is held or the hold couldn't be
checked."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.propose.fact.conftest import NAME, OLD
from tests.orchestrator.propose.fact.held.conftest import (
    HELD,
    HoldsReader,
    an_update,
    hold,
    own,
    updating_to,
)

VALUES = (NAME, OLD, HELD, "41.27", "zq")


def said(flow, steps):
    return [step.reason for step in steps] + [entry.line for entry in flow.of(StageLine)]


def test_rule_30_no_line_or_reason_of_a_held_update_names_the_dependency_or_a_version(fact_flow):
    hold(fact_flow)
    updating_to(fact_flow, HELD)
    steps = [fact_flow.step() for _ in range(5)]
    [line] = [entry for entry in own(fact_flow, StageLine) if entry.stage is Stage.PROPOSE]
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, "the update is held")
    for value in VALUES:
        assert not any(value in text for text in said(fact_flow, steps))


def test_rule_30_no_refusal_names_the_dependency_or_a_version(fact_flow):
    hold(fact_flow)
    updating_to(fact_flow, HELD)
    fact_flow.held_updates = HoldsReader(an_update(new="41.27"))
    step = fact_flow.step()
    assert step.kind is StepKind.REFUSED
    for value in VALUES:
        assert value not in step.reason
