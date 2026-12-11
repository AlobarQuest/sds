"""Rule 6 for work a fact started, when its dependency update is past the client's version limit
(D-137): Propose keeps no proposal version, and its line says nothing was needed, because the
client's version limit stops it. Every later stage gets one "nothing was needed" line that says so,
and the work finishes, with no stop and no alert."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, StageLine, Stopped
from sds.orchestrator.kind_of_work import WHY_PROPOSE_ENDS_THE_WORK, WhyProposeEndsTheWork
from sds.orchestrator.next_move import AFTER_PROPOSE
from sds.orchestrator.stages import ORDER, Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.orchestrator.propose.fact.conftest import (
    NAME,
    NEW,
    OLD,
    FactFlow,
    LimitsReader,
    MemberReader,
    below,
    with_dependency,
)

STOPS_IT = WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT


def past_the_limit(flow):
    with_dependency(flow)
    flow.version_limits = LimitsReader(below("8.0.0"))


def lines_at(flow, stage):
    return [entry for entry in flow.of(StageLine) if entry.stage is stage]


def test_rule_6_propose_says_nothing_was_needed_and_why(fact_flow):
    past_the_limit(fact_flow)
    assert fact_flow.step().kind is StepKind.RAN
    [line] = lines_at(fact_flow, Stage.PROPOSE)
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, STOPS_IT.value)
    assert line.facts == (WHY_PROPOSE_ENDS_THE_WORK.said(STOPS_IT),)
    assert fact_flow.of(Proposed) == []


def test_rule_6_every_later_stage_gets_one_line_and_the_work_finishes(fact_flow):
    fact_flow.join_watch_and_report()
    past_the_limit(fact_flow)
    steps = [fact_flow.step() for _ in range(5)]
    assert steps[-1].kind is StepKind.FINISHED
    assert not any(step.alert for step in steps)
    assert AFTER_PROPOSE == ORDER[ORDER.index(Stage.PROPOSE) + 1 : -1]
    for stage in AFTER_PROPOSE:
        [line] = lines_at(fact_flow, stage)
        assert line.outcome is Outcome.NOTHING_NEEDED
        assert line.line == f"nothing was needed, because {STOPS_IT.value}"
    [line] = lines_at(fact_flow, Stage.WATCH_AND_REPORT)
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
    assert fact_flow.of(Proposed) == []
    assert fact_flow.of(Stopped) == []
    assert fact_flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)


def test_rule_6_no_line_or_reason_names_the_dependency_or_a_version(fact_flow):
    past_the_limit(fact_flow)
    steps = [fact_flow.step() for _ in range(5)]
    said = [step.reason for step in steps] + [entry.line for entry in fact_flow.of(StageLine)]
    for value in (NAME, OLD, NEW, "8.0.0", "zq"):
        assert not any(value in text for text in said)


def test_rule_6_the_whole_run_from_each_point_ends_the_same():
    whole_flow = FactFlow()
    past_the_limit(whole_flow)
    assert whole_flow.run().kind is StepKind.FINISHED
    whole = list(whole_flow.record.kept)
    for length in range(1, len(whole)):
        again = FactFlow()
        past_the_limit(again)
        again.record.kept = whole[:length]
        again.members = MemberReader(*whole_flow.members.kept)
        again.now = again.start + timedelta(minutes=length + 1)
        assert again.run().kind is StepKind.FINISHED
        assert again.record.kept == whole
