"""Rule 5 at Verify: a dependency update whose base moved ends by moving forward to the last stage,
never back to Make or to Decide (D-124)."""

from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import ORDER, Stage


def test_rule_5_a_base_that_moved_ends_by_moving_forward_to_the_last_stage(updating):
    flow = updating.flow
    updating.at_base = "1.2.4"
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    flow.run()
    visited = [ORDER.index(stage) for stage, _ in flow.visits()]
    assert visited == sorted(visited)
    assert flow.visits()[-1] == (ORDER[-1], 1)
    assert [stage for stage, _ in flow.visits()].count(Stage.DECIDE) == 1
