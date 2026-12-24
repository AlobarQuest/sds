"""Rule 8, the client's path's part: work a house rule approved isn't the client's to cancel. The
read doesn't offer it, and the instance refuses it whatever a page showed."""

import pytest

from sds.orchestrator.entries import Cancelled
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.cancel.test_the_cancel_route import (
    CANT_CANCEL,
    answered,
    offered,
    says,
)


@pytest.mark.parametrize("door", Door)
@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_rule_8_work_a_house_rule_approved_isnt_offered_a_cancel_and_is_refused_one(
    cancel, watching, flow, application_with, headers, door, stage
):
    says(flow, door, Approval.A_HOUSE_RULE)
    watching.run_to(stage)
    assert offered(application_with, headers, flow) == []
    assert answered(cancel()) == CANT_CANCEL
    assert flow.of(Cancelled) == []
