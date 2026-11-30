"""Rule 4, the conveyor's part: work that stands nowhere can only go to Intake."""

from sds.orchestrator.stages import Stage


def test_rule_4_the_first_move_is_to_intake(flow):
    flow.step()
    assert flow.visits() == [(Stage.INTAKE, 1)]
