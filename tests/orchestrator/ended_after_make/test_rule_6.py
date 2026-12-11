"""Rule 6 and D-148: work closed or cancelled at Make or later moves to Watch and report. Each stage
strictly after where it stood gets one "nothing was needed" line whose reason is the close or the
cancel, by the instance; the stage where it stood keeps only its close or its cancel (D-151 is
open); Watch and report's own line names each round branch, and the work finishes."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Moved, Outcome, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import (
    ENDED_AT,
    ENDED_AT_IDS,
    ENDINGS,
    after,
    deleted,
    ended_at,
    lines_at,
)


@pytest.mark.parametrize(("stage", "how"), ENDED_AT, ids=ENDED_AT_IDS)
def test_rule_6_each_later_stage_says_nothing_was_needed_and_watch_and_report_names_the_branch(
    stage, how
):
    watching = ended_at(stage, how)
    flow = watching.flow
    assert watching.run().kind is StepKind.FINISHED
    _, because = ENDINGS[how]
    for later in after(stage):
        [line] = lines_at(flow, later)
        assert (line.round, line.outcome, line.line, line.by) == (
            1,
            Outcome.NOTHING_NEEDED,
            because,
            flow.instance,
        )
    [line] = watching.lines()
    assert (line.outcome, line.line, line.by) == (Outcome.DONE, deleted(flow), flow.instance)
    assert flow.step().kind is StepKind.FINISHED


@pytest.mark.parametrize(("stage", "how"), ENDED_AT, ids=ENDED_AT_IDS)
def test_rule_6_the_stage_where_it_stood_keeps_only_its_close_or_its_cancel(stage, how):
    watching = ended_at(stage, how)
    flow = watching.flow
    watching.run()
    assert lines_at(flow, stage) == []
    assert len(flow.of(Closed)) + len(flow.of(Cancelled)) == 1
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    assert [visit for visit in flow.visits() if visit[0] is Stage.WATCH_AND_REPORT] == [
        (Stage.WATCH_AND_REPORT, 1)
    ]
    assert flow.stages[stage].given == []


def test_rule_6_the_lines_come_before_the_move_to_watch_and_report():
    watching = ended_at(Stage.MAKE, "closed")
    flow = watching.flow
    assert flow.step().kind is StepKind.MOVED
    last = flow.record.kept[-3:]
    assert [(type(entry), entry.stage) for entry in last] == [
        (StageLine, Stage.VERIFY),
        (StageLine, Stage.RELEASE),
        (Moved, Stage.WATCH_AND_REPORT),
    ]
