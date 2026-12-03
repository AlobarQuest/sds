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


def test_rule_8_a_cancel_that_loses_the_race_to_a_house_rule_approval_is_refused(flow, cancel):
    """Decide's line, naming a house rule, is added between the path's read and its add."""
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "approved", facts=(APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    )
    flow.run_to(Stage.DECIDE)

    class DecidesFirst:
        def entries(self, work):
            return flow.record.entries(work)

        def add(self, entry):
            flow.step()
            flow.record.add(entry)

    answer = cancel(record=DecidesFirst())
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.A_HOUSE_RULE.value in answer.reason
    assert len(flow.of(Cancelled)) == 1
    assert flow.step().kind is not StepKind.CANCELLED
