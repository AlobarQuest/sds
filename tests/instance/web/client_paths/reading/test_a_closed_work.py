"""The read route says a work the Warden closed is closed, beside whether it's cancelled."""

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.record.reading.conftest import asked_for


def test_a_closed_work_says_so(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    warden = Actor(ActorKind.WARDEN, "the Warden")
    flow.record.add(Closed(work=flow.work, stage=Stage.DECIDE, round=1, by=warden, at=flow.now))
    place = read().json()["works"][0]["place"]
    assert (place["closed"], place["cancelled"]) == (True, False)
