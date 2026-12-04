"""Rule 21 for work a fact starts, at Propose: what the conveyor isn't joined to, or can't read, is
refused with nothing stored, so a later step tries again; and a step run again adds nothing."""

from datetime import timedelta

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed, StageLine, Stopped
from sds.orchestrator.stages import Stage
from tests.orchestrator.propose.fact.conftest import FactFlow, MemberReader, RaisingReader


@pytest.mark.parametrize(
    ("missing", "named"),
    [
        ("members", "the member's record"),
        ("facts", "the declared kinds of fact"),
        ("texts", "the declared proposal texts"),
    ],
)
def test_rule_21_what_isn_t_joined_is_refused_by_name_and_nothing_is_stored(
    fact_flow, missing, named
):
    setattr(fact_flow, missing, None)
    kept = list(fact_flow.record.kept)
    step = fact_flow.step()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert named in step.reason
    assert fact_flow.record.kept == kept


def test_rule_21_the_conveyor_s_defaults_join_nothing_and_are_refused():
    flow = FactFlow()
    flow.run_to(Stage.PROPOSE)
    plain = super(FactFlow, flow).orchestrator
    kept = list(flow.record.kept)
    step = plain.step(flow.work, flow.now)
    assert step.kind is StepKind.REFUSED
    for named in ("the member's record", "the declared kinds of fact", "the declared proposal"):
        assert named in step.reason
    assert flow.record.kept == kept


def test_rule_21_a_reader_that_raises_is_refused_by_its_type_only(fact_flow):
    reader = fact_flow.members
    fact_flow.members = RaisingReader()
    kept = list(fact_flow.record.kept)
    step = fact_flow.step()
    assert step.kind is StepKind.REFUSED
    assert "ConnectionError" in step.reason
    assert "private detail" not in step.reason
    assert fact_flow.record.kept == kept
    fact_flow.members = reader
    assert fact_flow.step().kind is StepKind.RAN
    assert len(fact_flow.of(Proposed)) == 1


def test_rule_21_a_later_step_with_them_joined_writes_the_version(fact_flow):
    texts = fact_flow.texts
    fact_flow.texts = None
    assert fact_flow.step().kind is StepKind.REFUSED
    fact_flow.texts = texts
    assert fact_flow.step().kind is StepKind.RAN
    assert len(fact_flow.of(Proposed)) == 1


def test_rule_21_a_step_run_again_after_the_version_is_stored_adds_nothing_twice(fact_flow):
    fact_flow.step()
    fact_flow.step()
    whole = list(fact_flow.record.kept)
    assert len(fact_flow.of(Proposed)) == 1
    assert len([e for e in fact_flow.of(StageLine) if e.stage is Stage.PROPOSE]) == 1
    # Back to the point just after the version was stored: the stage gives done, and only once.
    fact_flow.record.kept = whole[:-1]
    fact_flow.now += timedelta(minutes=5)
    assert fact_flow.step().kind is StepKind.RAN
    assert fact_flow.record.kept == whole


def test_rule_21_the_version_written_again_from_the_same_record_is_a_repeat(fact_flow):
    fact_flow.step()
    whole = list(fact_flow.record.kept)
    fact_flow.record.kept = whole[:-1]
    fact_flow.now += timedelta(minutes=5)
    fact_flow.step()
    assert fact_flow.record.kept == whole
    assert fact_flow.of(Stopped) == []


def test_rule_21_the_whole_run_from_each_point_ends_the_same():
    whole_flow = FactFlow()
    whole_flow.run_to(Stage.DECIDE)
    whole = list(whole_flow.record.kept)
    for length in range(1, len(whole)):
        again = FactFlow()
        again.record.kept = whole[:length]
        again.members = MemberReader(*whole_flow.members.kept)
        again.now = again.start + timedelta(minutes=length + 1)
        again.run_to(Stage.DECIDE)
        assert again.record.kept == whole
