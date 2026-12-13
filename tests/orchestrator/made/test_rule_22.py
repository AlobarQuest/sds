"""Rule 22, for what Make made: a model's reply can never give a candidate. `Made` rests only on a
module's reply, so a stage that names a model's reply is refused and nothing is recorded."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Made
from sds.orchestrator.stage_contract import MADE_ON_A_REPLY_NOT_A_MODULES
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import MODEL_CALL, calls_then_makes


def test_rule_22_made_naming_a_models_reply_is_refused_and_records_nothing(flow):
    calls_then_makes(flow, call=MODEL_CALL)
    flow.run_to(Stage.MAKE)
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    kept = len(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.REFUSED
    assert MADE_ON_A_REPLY_NOT_A_MODULES in step.reason
    assert len(flow.record.kept) == kept
    assert flow.of(Made) == []
