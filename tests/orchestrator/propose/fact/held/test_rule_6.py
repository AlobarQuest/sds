"""Rule 6 for work a fact started, when a hold holds its dependency update (D-156): Propose keeps no
proposal version, and its line says nothing was needed, because the update is held. Every later
stage gets one "nothing was needed" line that says so, and the work finishes, with no stop and no
alert."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, StageLine, Stopped
from sds.orchestrator.kind_of_work import WHY_PROPOSE_ENDS_THE_WORK, WhyProposeEndsTheWork
from sds.orchestrator.next_move import AFTER_PROPOSE
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.orchestrator.propose.fact.held.conftest import HELD, hold, own, updating_to

HELD_IT = WhyProposeEndsTheWork.THE_UPDATE_IS_HELD


def held_update(flow):
    hold(flow)
    updating_to(flow, HELD)


def lines_at(flow, stage):
    return [entry for entry in own(flow, StageLine) if entry.stage is stage]


def test_rule_6_propose_says_nothing_was_needed_because_the_update_is_held(fact_flow):
    held_update(fact_flow)
    assert fact_flow.step().kind is StepKind.RAN
    [line] = lines_at(fact_flow, Stage.PROPOSE)
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, "the update is held")
    assert line.facts == (WHY_PROPOSE_ENDS_THE_WORK.said(HELD_IT),)
    assert own(fact_flow, Proposed) == []


def test_rule_6_every_later_stage_gets_one_line_and_the_work_finishes(fact_flow):
    fact_flow.join_watch_and_report()
    held_update(fact_flow)
    steps = [fact_flow.step() for _ in range(5)]
    assert steps[-1].kind is StepKind.FINISHED
    assert not any(step.alert for step in steps)
    for stage in AFTER_PROPOSE:
        [line] = lines_at(fact_flow, stage)
        assert (line.outcome, line.line) == (
            Outcome.NOTHING_NEEDED,
            "nothing was needed, because the update is held",
        )
    [line] = lines_at(fact_flow, Stage.WATCH_AND_REPORT)
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
    assert fact_flow.of(Stopped) == []
    assert fact_flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
