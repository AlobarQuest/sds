"""A failed Release line that says the default branch moved sends the work to Make in the next
round, with nothing accounted for and without asking the budget. Every other failed Release is
still a case the model doesn't state."""

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import WHY_THE_WORK_ENDS, WhyTheWorkEnds
from sds.orchestrator.next_move import MoveTo, UnstatedCaseError, next_move
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import NOT_SAID, line, place_at

SPENT = {"model_calls": 5, "cost": 500}


@pytest.mark.parametrize("attempts", [1, 3])
@pytest.mark.parametrize("round", [1, 2, 3])
@pytest.mark.parametrize("used", [{}, SPENT])
def test_a_branch_move_goes_round_again_whatever_the_budget(flow, attempts, round, used):
    place = place_at(flow, Stage.RELEASE, round, line=line(flow, round=round), **used)
    then = next_move(place, Outcome.FAILED, Budget(attempts=attempts, cost=100))
    assert then == MoveTo(Stage.MAKE, round + 1)
    assert then.accounts_for == ()


@pytest.mark.parametrize("facts", NOT_SAID.values(), ids=NOT_SAID.keys())
def test_any_other_failed_release_line_is_still_unstated(flow, facts):
    place = place_at(flow, Stage.RELEASE, line=line(flow, facts=facts))
    with pytest.raises(UnstatedCaseError, match="^Release failed$"):
        next_move(place, Outcome.FAILED, flow.budget)


def test_a_failed_release_with_no_line_is_still_unstated(flow):
    with pytest.raises(UnstatedCaseError, match="^Release failed$"):
        next_move(place_at(flow, Stage.RELEASE), Outcome.FAILED, flow.budget)


def test_verifys_out_of_date_fact_on_releases_line_is_not_a_branch_move(flow):
    said = WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE)
    place = place_at(flow, Stage.RELEASE, line=line(flow, facts=(said,)))
    with pytest.raises(UnstatedCaseError, match="^Release failed$"):
        next_move(place, Outcome.FAILED, flow.budget)
