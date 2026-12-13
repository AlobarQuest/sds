"""Rule 11 for a launch left at Make (D-165): the conveyor writes the `LaunchLeft` entry that Make's
done line gives, by the instance, beside the line, and the work goes on to Verify. It isn't stopped
and doesn't wait."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import LaunchLeft, Outcome, StageLine, WhyLeft
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.make_part.conftest import THE_MEMBER, THE_PART, MakingFlow, Reader, gives

LINE = "Make made the candidate, and the launch was left for the landlord's time limit"


@pytest.fixture
def left_at_make():
    flow = MakingFlow(Reader(gives(THE_MEMBER, THE_PART)))
    flow.run_to(Stage.MAKE)
    return flow


@pytest.mark.parametrize("why", list(WhyLeft))
def test_rule_11_a_launch_left_is_recorded_by_the_instance_and_the_work_reaches_verify(
    left_at_make, why
):
    flow = left_at_make
    flow.stages[Stage.MAKE].script = lambda given: Returned(Outcome.DONE, LINE, left=why)
    step = flow.step()
    assert (step.kind, step.alert) == (StepKind.RAN, False)
    [left] = flow.of(LaunchLeft)
    assert (left.work, left.stage, left.round, left.by, left.why) == (
        flow.work,
        Stage.MAKE,
        1,
        flow.instance,
        why,
    )
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.MAKE]
    assert (line.outcome, line.line, line.by) == (Outcome.DONE, LINE, flow.instance)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert flow.step().kind is StepKind.RAN
    assert len(flow.stages[Stage.VERIFY].given) == 1


def test_rule_11_a_step_run_again_adds_the_launch_left_once(left_at_make):
    flow = left_at_make
    flow.stages[Stage.MAKE].script = lambda given: Returned(
        Outcome.DONE, LINE, left=WhyLeft.REFUSED
    )
    flow.step()
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert len(flow.of(LaunchLeft)) == 1


def test_rule_11_a_done_line_with_nothing_left_adds_no_launch_left(left_at_make):
    flow = left_at_make
    assert flow.step().kind is StepKind.RAN
    assert flow.of(LaunchLeft) == []
