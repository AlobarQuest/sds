"""Rule 35 for work a fact starts, at Propose: the Warden's stop is asked before the version is
written, and a stop that isn't clear holds the work with nothing read or stored."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed
from sds.orchestrator.stop import Switch


def raises(stage):
    raise OSError("the switch can't be reached")


ANSWERS = {
    "stopped": lambda stage: Switch.STOPPED,
    "can't be read": lambda stage: Switch.UNREADABLE,
    "no answer": lambda stage: None,
    "an error": raises,
}


@pytest.mark.parametrize("answer", ANSWERS)
def test_rule_35_a_stop_that_isn_t_clear_holds_the_version_unwritten(fact_flow, answer):
    fact_flow.stop.script = ANSWERS[answer]
    kept = list(fact_flow.record.kept)
    assert fact_flow.step().kind is StepKind.HELD
    assert fact_flow.record.kept == kept
    assert fact_flow.of(Proposed) == []
    assert fact_flow.members.read == []


def test_rule_35_once_the_stop_is_clear_the_version_is_written(fact_flow):
    fact_flow.stop.script = ANSWERS["stopped"]
    fact_flow.step()
    fact_flow.stop.script = lambda stage: Switch.CLEAR
    assert fact_flow.step().kind is StepKind.RAN
    assert len(fact_flow.of(Proposed)) == 1
