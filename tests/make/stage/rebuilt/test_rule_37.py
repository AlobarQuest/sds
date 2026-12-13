"""Rule 37: a model's work has a budget. Make for an update calls no model, so in a round rebuilt
because the default branch moved it never meets the budget's check: Make's stage runs on the
conveyor in both rounds, with scripted Verify and Release and Release failing in round 1 saying the
default branch moved, and in round 2 reads the new head and runs to its done line under a budget
that refuses any model call."""

from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall
from sds.orchestrator.entries import Made, Outcome, StageLine, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import CANDIDATE, HEAD_READ, WRITE
from tests.make.stage.rebuilt.conftest import NEW_COMMIT, NEW_HEAD, WRITTEN
from tests.orchestrator.branch_moved.conftest import release_fails_once_with_the_fact


def test_rule_37_make_for_an_update_in_the_rebuilt_round_places_no_model_call(making):
    flow = making.to_make()
    release_fails_once_with_the_fact(flow)
    # A model's cost of 0 refuses every model call at Make: a call placed would stop the work.
    flow.budget = Budget(attempts=3, cost=0)
    flow.run_to(Stage.VERIFY)
    flow.run_to(Stage.MAKE)
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    assert (place.round, place.rebuilt_rounds) == (2, (2,))
    assert flow.budget.refuses_a_model_call(place) is not None
    making.heads[HEAD_READ] = NEW_HEAD
    making.writes[WRITE] = WRITTEN
    flow.run_to(Stage.VERIFY)
    makes = [line for line in flow.of(StageLine) if line.stage is Stage.MAKE]
    assert [(line.round, line.outcome) for line in makes] == [(1, Outcome.DONE), (2, Outcome.DONE)]
    assert [(made.round, made.candidate.base, made.candidate.commit) for made in flow.of(Made)] == [
        (1, CANDIDATE.base, CANDIDATE.commit),
        (2, NEW_HEAD, NEW_COMMIT),
    ]
    assert not any(isinstance(called.call, ModelCall) for called in making.calls())
    assert flow.of(Stopped) == []
