"""On the conveyor, a rebuilt round in which Make and Verify each needed nothing ends the work, for
either door, with no further round: Release doesn't run in it, and Watch and report does."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.orchestrator.nothing_left.conftest import DOORS, later_lines, nothing_left_in


@pytest.mark.parametrize("last", [2, 3], ids=["round 2", "round 3"])
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_the_work_finishes_in_that_round_with_no_further_round(flow, door, last):
    nothing_left_in(flow, door, last)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, last)
    assert max(round for _, round in flow.visits()) == last


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_release_does_not_run_in_that_round_and_watch_and_report_does(flow, door):
    nothing_left_in(flow, door)
    flow.run_accepted()
    assert [given.round for given in flow.stages[Stage.RELEASE].given] == [1]
    [watched] = later_lines(flow, 2)[1:]
    assert watched == (Stage.WATCH_AND_REPORT, Outcome.NOTHING_NEEDED, NOTHING_LINE)
