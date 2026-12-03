"""The client may cancel their own request that came to the Warden, until Release starts (D-109).

Such work came in through the "someone asked" door, and nothing approved it at Decide.
"""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.cancelling import refusal_to_cancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import CameToTheWarden, Cancelled, CaseForTheWarden
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage


@pytest.fixture
def came(flow):
    flow.run_to(Stage.PROPOSE)
    flow.record.add(
        CameToTheWarden(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.model_actor,
            at=flow.now,
            case=CaseForTheWarden.NOT_OFFERED,
        )
    )
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN


def test_who_may_cancel_lets_the_client_cancel_it(flow, came):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.came_to_the_warden is not None
    assert refusal_to_cancel(place) is None


def test_the_path_stores_the_cancel_and_the_work_goes_no_further(flow, came, cancel):
    assert cancel() == STORED
    [entry] = flow.of(Cancelled)
    assert (entry.stage, entry.round) == (Stage.PROPOSE, 1)
    assert flow.step().kind is StepKind.CANCELLED
    assert (
        flow.orchestrator.past_limit(flow.work, flow.now + flow.limits.of(Stage.PROPOSE) * 2)
        is None
    )
