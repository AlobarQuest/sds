"""The client may cancel until Release starts. In a round rebuilt after the default branch moved,
Release started in the round before, so the cancel is refused."""

from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import line, moved, release_fails_once_with_the_fact


def test_a_rebuilt_round_read_from_the_record_refuses_a_cancel(flow):
    entries = (moved(flow, Stage.RELEASE, 1), line(flow), moved(flow, Stage.MAKE, 2))
    place = where_it_stands(flow.work, entries)
    assert refusal_to_cancel(place) is CantCancel.RELEASE_STARTED


def test_on_the_conveyor_a_rebuilt_round_refuses_a_cancel(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    flow.run()
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert (place.stage, place.round) == (Stage.VERIFY, 2)
    assert refusal_to_cancel(place) is CantCancel.RELEASE_STARTED
