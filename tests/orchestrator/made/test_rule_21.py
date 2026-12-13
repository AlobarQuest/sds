"""Rule 21, for what Make made: running the same step again does no harm, and records no second
`Made`."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Made
from sds.orchestrator.stage_contract import MADE_IN_A_MADE_ROUND
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import calls_then_makes, made


def test_rule_21_running_the_made_step_again_records_no_second_made(flow):
    calls_then_makes(flow)
    flow.run_to(Stage.MAKE)
    flow.step()
    flow.step()
    flow.stages[Stage.MAKE].script = lambda given: made()
    assert flow.step().kind is StepKind.RAN
    again = flow.step()
    assert again.kind is StepKind.REFUSED
    assert MADE_IN_A_MADE_ROUND in again.reason
    assert len(flow.of(Made)) == 1
