"""Rule 8, the "cancel my work" path's part: work a house rule approved can't be cancelled."""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("door", Door)
@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_rule_8_the_path_refuses_to_cancel_work_a_house_rule_approved(flow, cancel, door, stage):
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "taken in", facts=(DOOR.said(door),)
    )
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "approved", facts=(APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    )
    flow.run_to(stage)
    answer = cancel()
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.A_HOUSE_RULE.value in answer.reason
    assert flow.of(Cancelled) == []
    assert flow.step().kind is not StepKind.CANCELLED
