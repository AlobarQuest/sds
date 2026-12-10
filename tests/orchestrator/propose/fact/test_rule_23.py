"""Rule 23 for work a fact starts, at Propose: a version whose filled text holds a secret's shape
isn't stored; the work stops, and the reason names only the shape's kind. Version limits that can't
be read are refused by the error's type, never its text."""

from sds.orchestrator.conveyor import KINDS_OF_SHAPE, StepKind
from sds.orchestrator.entries import Proposed, Stopped
from tests.orchestrator.propose.fact.conftest import (
    MemberReader,
    RaisingLimits,
    reported,
    secret_shaped,
    with_dependency,
)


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


def test_rule_23_limits_that_raise_a_secret_s_shape_are_refused_naming_only_the_type(fact_flow):
    held = secret_shaped()
    with_dependency(fact_flow)
    fact_flow.version_limits = RaisingLimits(f"the store said {held}")
    kept = list(fact_flow.record.kept)
    step = fact_flow.step()
    assert (step.kind, step.reason) == (
        StepKind.REFUSED,
        "the version limits couldn't be read: ConnectionError",
    )
    assert fact_flow.record.kept == kept
    assert not any(held in repr(entry) for entry in fact_flow.record.kept)
