"""The whole table of what happens next, and each case that the model doesn't state."""

from itertools import product

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.next_move import Finish, MoveTo, Stop, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage, following

BUDGET = Budget(attempts=2, cost=10)
GOOD = (Outcome.DONE, Outcome.NOTHING_NEEDED)


def place(flow, stage, round=1, decided=Outcome.DONE, made=None, accepted=True):
    return Place(
        work=flow.work,
        stage=stage,
        round=round,
        arrived_at=flow.start,
        decided=decided,
        made=made,
        accepted=accepted,
        door=Door.SOMEONE_ASKED,
        approved_by=Approval.THE_CLIENT,
    )


GOES_TO_THE_NEXT = [
    (stage, outcome)
    for stage, outcome in product(list(Stage)[:-1], GOOD)
    if (stage, outcome) != (Stage.DECIDE, Outcome.NOTHING_NEEDED)
]


@pytest.mark.parametrize(("stage", "outcome"), GOES_TO_THE_NEXT)
def test_work_goes_to_the_stage_that_follows(flow, stage, outcome):
    then = next_move(place(flow, stage, round=2), outcome, BUDGET)
    assert then == MoveTo(following(stage), 2)


@pytest.mark.parametrize("outcome", GOOD)
def test_work_finishes_after_the_last_stage(flow, outcome):
    assert next_move(place(flow, Stage.WATCH_AND_REPORT), outcome, BUDGET) == Finish()


@pytest.mark.parametrize("outcome", GOOD)
def test_release_waits_for_acceptance(flow, outcome):
    then = next_move(place(flow, Stage.VERIFY, accepted=False), outcome, BUDGET)
    assert isinstance(then, Wait)


def test_a_round_that_fails_at_verify_goes_round_again(flow):
    then = next_move(place(flow, Stage.VERIFY), Outcome.FAILED, BUDGET)
    assert then == MoveTo(Stage.MAKE, 2)


def test_a_round_that_fails_at_make_goes_round_again_with_verify_accounted_for(flow):
    then = next_move(place(flow, Stage.MAKE), Outcome.FAILED, BUDGET)
    assert then == MoveTo(Stage.MAKE, 2, accounts_for=(Stage.VERIFY,))


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_the_last_round_that_fails_stops(flow, stage):
    assert isinstance(next_move(place(flow, stage, round=2), Outcome.FAILED, BUDGET), Stop)


FAILS_UNSTATED = [stage for stage in Stage if stage not in (Stage.MAKE, Stage.VERIFY)]


@pytest.mark.parametrize("stage", FAILS_UNSTATED)
def test_a_failure_the_model_does_not_state_is_refused_by_name(flow, stage):
    with pytest.raises(UnstatedCaseError, match=f"{stage.value} failed"):
        next_move(place(flow, stage), Outcome.FAILED, BUDGET)


@pytest.mark.parametrize("stage", FAILS_UNSTATED)
def test_work_whose_next_step_is_unstated_stays_where_it_is_with_an_alert(flow, stage):
    flow.stages[stage].always(Outcome.FAILED)
    steps = [flow.run_accepted(), flow.run()]
    assert [(step.kind, step.alert) for step in steps] == [(StepKind.REFUSED, True)] * 2
    assert f"{stage.value} failed" in steps[0].reason
    assert flow.visits()[-1][0] is stage


@pytest.mark.parametrize("decided", [Outcome.NOTHING_NEEDED, None])
@pytest.mark.parametrize("outcome", GOOD)
@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.RELEASE])
def test_a_change_that_nothing_decided_is_refused_by_name(flow, stage, outcome, decided):
    """The conveyor never moves such work past Decide; a record that holds it is refused."""
    here = place(flow, stage, decided=decided)
    with pytest.raises(UnstatedCaseError, match=f"{stage.value} was reached without a done line"):
        next_move(here, outcome, BUDGET)


def test_a_candidate_that_verify_did_not_check_is_refused_by_name(flow):
    here = place(flow, Stage.VERIFY, made=Outcome.DONE)
    with pytest.raises(UnstatedCaseError, match="Verify checked nothing"):
        next_move(here, Outcome.NOTHING_NEEDED, BUDGET)


def test_what_make_did_in_another_round_is_not_this_rounds_candidate(flow):
    def make(given):
        flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
        return Returned(Outcome.DONE, "made")

    flow.stages[Stage.MAKE].script = make
    flow.run_to(Stage.VERIFY)
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    flow.step()
    flow.stages[Stage.VERIFY].always(Outcome.NOTHING_NEEDED)
    assert flow.run().kind is StepKind.WAITING


@pytest.mark.parametrize("stage", Stage)
@pytest.mark.parametrize("outcome", [Outcome.CALL, None, "done", True])
def test_anything_else_is_refused_by_name(flow, stage, outcome):
    with pytest.raises(UnstatedCaseError, match=stage.value):
        next_move(place(flow, stage), outcome, BUDGET)
