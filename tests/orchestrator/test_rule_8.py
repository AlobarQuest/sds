"""Rule 8, the orchestrator's part: work a house rule approved isn't the client's to cancel."""

import pytest

from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval, Door
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("stage", [Stage.DECIDE, Stage.MAKE, Stage.VERIFY])
@pytest.mark.parametrize("door", [*Door, None])
def test_rule_8_work_a_house_rule_approved_cant_be_cancelled(flow, door, stage):
    place = Place(
        work=flow.work,
        stage=stage,
        round=1,
        arrived_at=flow.start,
        decided=Outcome.DONE,
        door=door,
        approved_by=Approval.A_HOUSE_RULE,
    )
    assert refusal_to_cancel(place) is CantCancel.A_HOUSE_RULE


def test_rule_8_a_cancel_added_after_a_house_rule_approved_the_work_has_no_effect(flow):
    """The cancel read the record before Decide's line, and was added after it."""
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "approved", facts=(APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    )
    flow.run_to(Stage.DECIDE)
    flow.step()
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.DECIDE, round=1, by=flow.client, at=flow.now)
    )
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.cancelled is None
    assert refusal_to_cancel(place) is CantCancel.A_HOUSE_RULE
    assert flow.step().kind is not StepKind.CANCELLED
