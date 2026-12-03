"""Rule 8, the orchestrator's part: work a house rule approved isn't the client's to cancel."""

import pytest

from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.place import Place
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
