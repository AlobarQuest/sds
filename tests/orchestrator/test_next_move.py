"""The whole table of what happens next, and each case that the model doesn't state."""

from dataclasses import replace
from itertools import product

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import NotAccepted, Outcome, StageLine
from sds.orchestrator.kind_of_work import (
    DOOR,
    WHY_PROPOSE_ENDS_THE_WORK,
    WHY_THE_WORK_ENDS,
    Approval,
    Door,
    WhyProposeEndsTheWork,
    WhyTheWorkEnds,
)
from sds.orchestrator.next_move import Finish, MoveTo, Stop, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage, following
from tests.orchestrator.nothing_left.conftest import already_on_default_branch as already_on_in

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


def line_at(flow, stage, outcome=Outcome.FAILED, facts=()):
    return StageLine(
        work=flow.work,
        stage=stage,
        round=1,
        by=flow.instance,
        at=flow.start,
        outcome=outcome,
        line="a line",
        facts=facts,
    )


OUT_OF_DATE = (WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE),)
ENDS = MoveTo(Stage.WATCH_AND_REPORT, 1, accounts_for=(Stage.RELEASE,))


@pytest.mark.parametrize("budget", [BUDGET, Budget(attempts=1, cost=0)], ids=["left", "used up"])
def test_a_verify_failure_that_says_the_proposal_is_out_of_date_ends_the_work(flow, budget):
    here = replace(place(flow, Stage.VERIFY), line=line_at(flow, Stage.VERIFY, facts=OUT_OF_DATE))
    assert next_move(here, Outcome.FAILED, budget) == ENDS


def test_a_verify_failure_with_no_reason_goes_round_again_or_stops_as_before(flow):
    here = replace(place(flow, Stage.VERIFY), line=line_at(flow, Stage.VERIFY))
    assert next_move(here, Outcome.FAILED, BUDGET) == MoveTo(Stage.MAKE, 2)
    assert isinstance(next_move(here, Outcome.FAILED, Budget(attempts=1, cost=0)), Stop)


def test_a_reason_that_couldnt_be_read_goes_round_again_as_before(flow):
    twice = OUT_OF_DATE * 2
    here = replace(place(flow, Stage.VERIFY), line=line_at(flow, Stage.VERIFY, facts=twice))
    assert next_move(here, Outcome.FAILED, BUDGET) == MoveTo(Stage.MAKE, 2)


def test_a_make_failure_goes_round_again_as_before_whatever_its_line_holds(flow):
    here = replace(place(flow, Stage.MAKE), line=line_at(flow, Stage.MAKE, facts=OUT_OF_DATE))
    assert next_move(here, Outcome.FAILED, BUDGET) == MoveTo(
        Stage.MAKE, 2, accounts_for=(Stage.VERIFY,)
    )


VERSION_LIMIT = (WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT),)


def test_propose_needing_nothing_for_the_version_limit_ends_the_work(flow):
    line = line_at(flow, Stage.PROPOSE, Outcome.NOTHING_NEEDED, facts=VERSION_LIMIT)
    here = replace(place(flow, Stage.PROPOSE), line=line)
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == MoveTo(
        Stage.WATCH_AND_REPORT,
        1,
        accounts_for=(
            Stage.DECIDE,
            Stage.MAKE,
            Stage.VERIFY,
            Stage.RELEASE,
        ),
        because="the client's version limit stops it",
    )


def test_propose_needing_nothing_for_a_held_update_ends_the_work(flow):
    held = (WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.THE_UPDATE_IS_HELD),)
    line = line_at(flow, Stage.PROPOSE, Outcome.NOTHING_NEEDED, facts=held)
    here = replace(place(flow, Stage.PROPOSE), line=line)
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == MoveTo(
        Stage.WATCH_AND_REPORT,
        1,
        accounts_for=(Stage.DECIDE, Stage.MAKE, Stage.VERIFY, Stage.RELEASE),
        because="the update is held",
    )


@pytest.mark.parametrize("facts", [(), VERSION_LIMIT * 2], ids=["no fact", "said twice"])
def test_propose_needing_nothing_without_the_fact_moves_as_before(flow, facts):
    line = line_at(flow, Stage.PROPOSE, Outcome.NOTHING_NEEDED, facts=facts)
    here = replace(place(flow, Stage.PROPOSE), line=line)
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == MoveTo(Stage.DECIDE, 1)


def test_a_failed_propose_is_still_refused_by_name(flow):
    here = replace(place(flow, Stage.PROPOSE), line=line_at(flow, Stage.PROPOSE))
    with pytest.raises(UnstatedCaseError, match="Propose failed"):
        next_move(here, Outcome.FAILED, BUDGET)


def rebuilt(flow, door: Door | None = Door.SOMEONE_ASKED, **changes):
    """Verify in round 2, rebuilt because the default branch moved, where Make needed nothing."""
    made = Outcome.NOTHING_NEEDED
    here = replace(place(flow, Stage.VERIFY, round=2, made=made, accepted=False), door=door)
    return replace(here, **({"rebuilt_rounds": (2,)} | changes))


def already_on_default_branch(round):
    """The end, as `next_move` gives it, naming `round`."""
    return MoveTo(
        Stage.WATCH_AND_REPORT,
        round,
        accounts_for=(Stage.RELEASE,),
        because=already_on_in(round),
    )


@pytest.mark.parametrize("door", list(Door), ids=lambda one: one.name)
def test_a_rebuilt_round_with_nothing_left_to_change_ends_the_work(flow, door):
    assert next_move(
        rebuilt(flow, door), Outcome.NOTHING_NEEDED, BUDGET
    ) == already_on_default_branch(2)


def test_the_end_names_the_round_it_is_in(flow):
    here = rebuilt(flow, round=3, rebuilt_rounds=(2, 3))
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == already_on_default_branch(3)


def test_a_rebuilt_round_with_no_make_line_does_not_end_as_before(flow):
    with pytest.raises(UnstatedCaseError, match="doesn't say whether the change is the same"):
        next_move(rebuilt(flow, made=None), Outcome.NOTHING_NEEDED, BUDGET)
    something = rebuilt(flow, Door.SOMETHING_HAPPENED, made=None)
    assert next_move(something, Outcome.NOTHING_NEEDED, BUDGET) == MoveTo(
        Stage.RELEASE, 2, accepted_by_check=True
    )


def test_nothing_made_in_a_round_that_is_not_rebuilt_goes_on_as_before(flow):
    asked = rebuilt(flow, rebuilt_rounds=())
    assert isinstance(next_move(asked, Outcome.NOTHING_NEEDED, BUDGET), Wait)
    something = rebuilt(flow, Door.SOMETHING_HAPPENED, rebuilt_rounds=())
    assert next_move(something, Outcome.NOTHING_NEEDED, BUDGET) == MoveTo(
        Stage.RELEASE, 2, accepted_by_check=True
    )


def test_the_clients_not_accepting_such_a_round_still_ends_it_as_already_on_the_default_branch(
    flow,
):
    answer = NotAccepted(
        work=flow.work,
        stage=Stage.RELEASE,
        round=2,
        by=flow.client,
        at=flow.start,
        reason="a made-up reason",
    )
    here = rebuilt(flow, not_accepted=answer)
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == already_on_default_branch(2)


def test_the_clients_acceptance_of_such_a_round_still_ends_it_as_already_on_the_default_branch(
    flow,
):
    here = rebuilt(flow, accepted=True)
    assert next_move(here, Outcome.NOTHING_NEEDED, BUDGET) == already_on_default_branch(2)


def test_a_rebuilt_round_whose_door_couldnt_be_read_is_refused_by_name(flow):
    with pytest.raises(UnstatedCaseError, match=DOOR.unread):
        next_move(rebuilt(flow, door=None), Outcome.NOTHING_NEEDED, BUDGET)


def test_verify_done_after_make_needed_nothing_in_a_rebuilt_round_does_not_end(flow):
    with pytest.raises(UnstatedCaseError, match="doesn't say whether the change is the same"):
        next_move(rebuilt(flow), Outcome.DONE, BUDGET)
    something = rebuilt(flow, Door.SOMETHING_HAPPENED)
    assert next_move(something, Outcome.DONE, BUDGET) == MoveTo(
        Stage.RELEASE, 2, accepted_by_check=True
    )
