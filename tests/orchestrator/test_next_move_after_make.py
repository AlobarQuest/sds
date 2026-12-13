"""What happens next after Make's "nothing was needed" line (D-165): with the fact that the
dependency was already at the approved version, the work ends in any round, as Propose's ending
does, with Verify and Release accounted for, and moves to Watch and report. Without the fact, it
goes on to Verify as before."""

from dataclasses import replace

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.kind_of_work import (
    WHY_MAKE_ENDS_THE_WORK,
    WHY_PROPOSE_ENDS_THE_WORK,
    Approval,
    Door,
    WhyMakeEndsTheWork,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.next_move import AFTER_MAKE, MoveTo, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stages import ORDER, Stage

BUDGET = Budget(attempts=2, cost=10)
ALREADY_THERE = WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION
SAID = (WHY_MAKE_ENDS_THE_WORK.said(ALREADY_THERE),)


def at_make(flow, round, facts):
    line = StageLine(
        work=flow.work,
        stage=Stage.MAKE,
        round=round,
        by=flow.instance,
        at=flow.start,
        outcome=Outcome.NOTHING_NEEDED,
        line="a line",
        facts=facts,
    )
    here = Place(
        work=flow.work,
        stage=Stage.MAKE,
        round=round,
        arrived_at=flow.start,
        decided=Outcome.DONE,
        door=Door.SOMETHING_HAPPENED,
        approved_by=Approval.A_HOUSE_RULE,
    )
    return replace(here, line=line)


def test_the_stages_after_make_are_verify_and_release():
    assert AFTER_MAKE == ORDER[ORDER.index(Stage.MAKE) + 1 : -1] == (Stage.VERIFY, Stage.RELEASE)


@pytest.mark.parametrize("round", [1, 2, 3])
def test_make_needing_nothing_with_the_fact_ends_the_work_in_any_round(flow, round):
    then = next_move(at_make(flow, round, SAID), Outcome.NOTHING_NEEDED, BUDGET)
    assert then == MoveTo(
        Stage.WATCH_AND_REPORT,
        round,
        accounts_for=(Stage.VERIFY, Stage.RELEASE),
        because="the dependency was already at the approved version",
    )


@pytest.mark.parametrize(
    "facts",
    [(), SAID * 2, (WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.THE_UPDATE_IS_HELD),)],
    ids=["no fact", "said twice", "Propose's fact"],
)
@pytest.mark.parametrize("round", [1, 2])
def test_make_needing_nothing_without_the_fact_goes_on_to_verify(flow, facts, round):
    then = next_move(at_make(flow, round, facts), Outcome.NOTHING_NEEDED, BUDGET)
    assert then == MoveTo(Stage.VERIFY, round)
