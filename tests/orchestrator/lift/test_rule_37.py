"""Rule 37, the Warden's lift: the round after a lift is a new round of Make, so the budget is asked
as it is for a failed round. When the budget refuses it, the work is stopped, as an alert, at the
held round, and doesn't move."""

from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Stopped
from sds.orchestrator.stages import Stage
from tests.orchestrator.lift.conftest import made_round_two


def test_rule_37_a_lift_on_work_whose_budget_is_used_up_stops_it_and_alerts(flow, lift):
    flow.budget = Budget(attempts=1, cost=100)
    moves = flow.of(Moved)
    lift()
    step = flow.step()
    assert (step.kind, step.reason, step.alert) == (StepKind.STOPPED, "all 1 attempts failed", True)
    [stopped] = flow.of(Stopped)
    assert (stopped.stage, stopped.round, stopped.by) == (
        Stage.WATCH_AND_REPORT,
        1,
        flow.instance,
    )
    assert flow.of(Moved) == moves
    assert made_round_two(flow) == []
    assert flow.step().kind is StepKind.STOPPED
    assert flow.of(Moved) == moves


def test_rule_37_a_lift_on_work_with_attempts_left_moves_it(flow, lift):
    flow.budget = Budget(attempts=2, cost=100)
    lift()
    assert flow.step().kind is StepKind.MOVED
    assert len(made_round_two(flow)) == 1
