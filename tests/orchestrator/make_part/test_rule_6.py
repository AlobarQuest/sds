"""Rule 6 for an install that changes nothing (D-165), on the conveyor with Make's own stage and
Watch and report's: when the head's lock file already holds the approved version, Make's line says
nothing was needed and why, Verify and Release each get one "nothing was needed" line that says
so, Watch and report gives its own line, and the work finishes, with no stop, no wait, and no
alert. When it doesn't, the work is stuck at Make."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import LaunchLeft, Outcome, StageLine, Stopped, Stuck, WhyLeft
from sds.orchestrator.kind_of_work import WHY_MAKE_ENDS_THE_WORK, WhyMakeEndsTheWork
from sds.orchestrator.next_move import AFTER_MAKE
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.make.stage.conftest import (
    LOCK,
    LOCK_ANSWERS,
    REMOVE,
    REMOVE_ANSWERS,
    THE_MEMBER,
    WRITE,
    WRITE_ANSWERS,
    Making,
)
from tests.make.stage.conftest import PART as THE_PART
from tests.orchestrator.make_part.conftest import MakingFlow, Reader, gives

ALREADY_THERE = WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION


def nothing_changed(lock=LOCK_ANSWERS["the approved version"], removed=REMOVE_ANSWERS["removed"]):
    """Work on the conveyor at Make whose install changes nothing, with the lock read's answer."""
    making = Making(MakingFlow(Reader(gives(THE_MEMBER, THE_PART))))
    making.flow.join_watch_and_report()
    making.writes = {WRITE: WRITE_ANSWERS["nothing to write"]}
    making.locks = {LOCK: lock}
    making.removes = {REMOVE: removed}
    making.to_make()
    return making


def lines_at(flow, stage):
    return [entry for entry in flow.of(StageLine) if entry.stage is stage]


def test_rule_6_every_stage_after_make_gets_one_line_and_the_work_finishes():
    making = nothing_changed()
    flow = making.flow
    step = flow.run()
    assert step.kind is StepKind.FINISHED
    [make] = lines_at(flow, Stage.MAKE)
    assert make.outcome is Outcome.NOTHING_NEEDED
    assert make.line.endswith("and the launch was removed")
    assert make.facts == (WHY_MAKE_ENDS_THE_WORK.said(ALREADY_THERE),)
    for stage in AFTER_MAKE:
        [line] = lines_at(flow, stage)
        assert (line.outcome, line.line) == (
            Outcome.NOTHING_NEEDED,
            f"nothing was needed, because {ALREADY_THERE.value}",
        )
    [line] = lines_at(flow, Stage.WATCH_AND_REPORT)
    assert (line.outcome, line.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
    assert flow.of(Stopped) == []
    assert flow.of(Stuck) == []
    assert flow.of(LaunchLeft) == []
    assert flow.stages[Stage.VERIFY].given == []
    assert flow.stages[Stage.RELEASE].given == []


def test_rule_6_no_step_of_the_ending_waits_stops_or_alerts():
    making = nothing_changed()
    steps = []
    for _ in range(200):
        steps.append(making.flow.step())
        if steps[-1].kind is StepKind.FINISHED:
            break
    assert steps[-1].kind is StepKind.FINISHED
    assert not any(step.alert for step in steps)
    assert all(step.kind is not StepKind.WAITING for step in steps)


def test_rule_6_a_removal_refused_records_the_launch_left_and_the_work_still_ends():
    making = nothing_changed(removed=REMOVE_ANSWERS["refused"])
    flow = making.flow
    assert flow.run().kind is StepKind.FINISHED
    [left] = flow.of(LaunchLeft)
    assert (left.stage, left.why) == (Stage.MAKE, WhyLeft.REFUSED)
    [make] = lines_at(flow, Stage.MAKE)
    assert make.line.endswith("the launch was left for the landlord's time limit")
    [line] = lines_at(flow, Stage.WATCH_AND_REPORT)
    assert line.line == NOTHING_LINE


def test_rule_6_a_lock_without_the_approved_version_is_stuck_at_make():
    making = nothing_changed(lock=LOCK_ANSWERS["another version"])
    flow = making.flow
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.STUCK, True)
    [stuck] = flow.of(Stuck)
    assert (stuck.stage, stuck.call_name) == (Stage.MAKE, LOCK)
    assert lines_at(flow, Stage.MAKE) == []
    assert flow.visits()[-1] == (Stage.MAKE, 1)
