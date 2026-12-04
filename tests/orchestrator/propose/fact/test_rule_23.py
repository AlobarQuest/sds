"""Rule 23 for work a fact starts, at Propose: a version whose filled text holds a secret's shape
isn't stored; the work stops, and the reason names only the shape's kind."""

from sds.orchestrator.conveyor import KINDS_OF_SHAPE, StepKind
from sds.orchestrator.entries import Proposed, Stopped
from tests.orchestrator.propose.fact.conftest import MemberReader, reported, secret_shaped


def test_rule_23_a_filled_secret_s_shape_stops_the_work_and_stores_no_version(fact_flow):
    held = secret_shaped()
    fact_flow.members = MemberReader(reported(values=(("library", held), ("version", "2.4.1"))))
    step = fact_flow.step()
    assert step.kind is StepKind.STOPPED
    assert step.reason.startswith("the proposal version holds a secret's shape: ")
    assert any(kind in step.reason for kind in KINDS_OF_SHAPE)
    assert held not in step.reason
    assert fact_flow.of(Proposed) == []
    [stopped] = fact_flow.of(Stopped)
    assert held not in stopped.reason
