"""On the conveyor, a rebuilt round in which Make and Verify each needed nothing ends the work, for
either door: Release and Watch and report each say the change was already live, naming the round,
with no acceptance, no alert, and no further round."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.nothing_left.conftest import (
    DOORS,
    acceptances_in,
    ended,
    later_lines,
    nothing_left_in,
)


@pytest.mark.parametrize("last", [2, 3], ids=["round 2", "round 3"])
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_the_work_finishes_and_says_the_change_was_already_live(flow, door, last):
    nothing_left_in(flow, door, last)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert later_lines(flow, last) == [
        (Stage.RELEASE, Outcome.NOTHING_NEEDED, ended(last)),
        (Stage.WATCH_AND_REPORT, Outcome.NOTHING_NEEDED, ended(last)),
    ]
    assert acceptances_in(flow, last) == []
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, last)
    assert max(round for _, round in flow.visits()) == last


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_the_rounds_before_it_were_accepted(flow, door):
    nothing_left_in(flow, door, 3)
    flow.run_accepted()
    assert [len(acceptances_in(flow, round)) for round in (1, 2)] == [1, 1]


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_no_step_raises_an_alert_and_no_later_stage_runs_in_that_round(flow, door):
    nothing_left_in(flow, door)
    steps = []
    while not steps or steps[-1].kind is not StepKind.FINISHED:
        assert len(steps) < 200
        steps.append(flow.step())
        if steps[-1].kind is StepKind.WAITING:
            flow.accept()
    assert not [step for step in steps if step.alert]
    assert [given.round for given in flow.stages[Stage.RELEASE].given] == [1]
    assert flow.stages[Stage.WATCH_AND_REPORT].given == []
