"""Rule 7 at Decide: no directive approves work the client asked for (HQ decision D-118), so Decide
asks the client even when the member has a directive, and never reads what covers."""

from sds.decide.stage import DecideStage
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.decide.conftest import KINDS, FailsIfRead


def test_rule_7_a_request_is_asked_of_the_client_and_what_covers_is_never_read(flow, deciding):
    flow.stages[Stage.DECIDE] = DecideStage(kinds=KINDS, reads=FailsIfRead())
    deciding.to_decide()
    assert flow.step().kind is StepKind.RAN
    assert [entry.stage for entry in flow.of(Called)][-1] is Stage.DECIDE
    assert flow.step().kind is StepKind.WAITING
    deciding.answer()
    assert flow.step().kind is StepKind.RAN
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert "the client approved" in line.line
