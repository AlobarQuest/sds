"""On the conveyor, a Release that fails saying the default branch moved sends the work to Make in
the next round, and Verify checks it again."""

from sds.orchestrator.entries import Outcome
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import release_fails_once_with_the_fact


def test_the_work_is_made_and_verified_again_in_the_next_round(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    flow.run()
    assert flow.visits()[-4:] == [
        (Stage.VERIFY, 1),
        (Stage.RELEASE, 1),
        (Stage.MAKE, 2),
        (Stage.VERIFY, 2),
    ]
    assert (Stage.RELEASE, 1, Outcome.FAILED) in flow.lines()
    assert where_it_stands(flow.work, flow.record.entries(flow.work)).rebuilt_rounds == (2,)


def test_no_stage_is_accounted_for_by_the_move(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    flow.run()
    assert not [line for line in flow.lines() if line[2] is Outcome.NOTHING_NEEDED]


def test_a_rebuild_is_not_refused_by_a_budget_of_one_attempt(flow):
    flow.budget = type(flow.budget)(attempts=1, cost=100)
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    flow.run()
    assert (Stage.MAKE, 2) in flow.visits()
