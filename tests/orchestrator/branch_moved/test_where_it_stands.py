"""Which rounds were rebuilt because the default branch moved, read from the record alone: Release's
failed line in round r says so, and round r + 1 exists."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import WHY_THE_WORK_ENDS, WhyTheWorkEnds
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import MOVED, NOT_SAID, line, moved


def rebuilt(flow, *entries):
    return where_it_stands(flow.work, entries).rebuilt_rounds


def test_a_branch_move_rebuilds_the_next_round(flow):
    entries = (moved(flow, Stage.RELEASE, 1), line(flow), moved(flow, Stage.MAKE, 2))
    assert rebuilt(flow, *entries) == (2,)


def test_each_branch_move_rebuilds_its_next_round(flow):
    entries = (
        moved(flow, Stage.RELEASE, 1),
        line(flow),
        moved(flow, Stage.MAKE, 2),
        moved(flow, Stage.RELEASE, 2),
        line(flow, round=2),
        moved(flow, Stage.MAKE, 3),
    )
    assert rebuilt(flow, *entries) == (2, 3)


@pytest.mark.parametrize("facts", NOT_SAID.values(), ids=NOT_SAID.keys())
def test_a_failed_release_that_does_not_say_it_rebuilds_nothing(flow, facts):
    entries = (moved(flow, Stage.RELEASE, 1), line(flow, facts=facts), moved(flow, Stage.MAKE, 2))
    assert rebuilt(flow, *entries) == ()


def test_the_fact_in_the_last_round_adds_nothing(flow):
    assert rebuilt(flow, moved(flow, Stage.RELEASE, 1), line(flow)) == ()


def test_the_fact_on_a_line_that_did_not_fail_rebuilds_nothing(flow):
    done = line(flow, outcome=Outcome.DONE, facts=(MOVED,))
    entries = (moved(flow, Stage.RELEASE, 1), done, moved(flow, Stage.MAKE, 2))
    assert rebuilt(flow, *entries) == ()


def test_a_failed_verify_rebuilds_nothing(flow):
    said = WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE)
    entries = (
        moved(flow, Stage.VERIFY, 1),
        line(flow, Stage.VERIFY, facts=()),
        moved(flow, Stage.MAKE, 2),
        moved(flow, Stage.VERIFY, 2),
        line(flow, Stage.VERIFY, 2, facts=(said,)),
        moved(flow, Stage.MAKE, 3),
    )
    assert rebuilt(flow, *entries) == ()
