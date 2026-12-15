"""Rule 6: every stage is accounted for. In a rebuilt round with nothing left to change, Release
says nothing was needed, that the change was already on the default branch, and which round; it
never says the change was live (D-167). Watch and report runs and gives its own line (D-148)."""

import re

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.orchestrator.nothing_left.conftest import DOORS, ended, later_lines, nothing_left_in


@pytest.mark.parametrize("last", [2, 3], ids=["round 2", "round 3"])
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_6_release_and_watch_and_report_each_say_the_change_was_already_on_the_default_branch(
    flow, door, last
):
    nothing_left_in(flow, door, last)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert later_lines(flow, last) == [
        (Stage.RELEASE, Outcome.NOTHING_NEEDED, ended(last)),
        (Stage.WATCH_AND_REPORT, Outcome.NOTHING_NEEDED, NOTHING_LINE),
    ]


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_6_every_stage_of_that_round_has_one_line(flow, door):
    nothing_left_in(flow, door)
    flow.run_accepted()
    assert [(stage, outcome) for stage, round, outcome in flow.lines() if round == 2] == [
        (Stage.MAKE, Outcome.NOTHING_NEEDED),
        (Stage.VERIFY, Outcome.NOTHING_NEEDED),
        (Stage.RELEASE, Outcome.NOTHING_NEEDED),
        (Stage.WATCH_AND_REPORT, Outcome.NOTHING_NEEDED),
    ]


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_6_the_ending_lines_never_say_the_change_was_live(flow, door):
    nothing_left_in(flow, door)
    flow.run_accepted()
    lines = [line for _, _, line in later_lines(flow, 2)]
    assert lines
    assert not any(re.search(r"\blive\b", line, re.IGNORECASE) for line in lines)
