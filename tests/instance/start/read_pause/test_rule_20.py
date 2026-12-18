"""Rule 20 for the pause before each running-commit read: the instance's start reads it, and a
missing or bad value refuses, naming it; a pause whose tries don't fit below Release's or Watch and
report's time limit refuses, naming the setting and the limit."""

import pytest

from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.read_pause import READ_PAUSE, READ_PAUSE_HIGHEST
from sds.watch_and_report.wait import WAIT

RELEASES = TIME_LIMIT_SETTING_OF[Stage.RELEASE]
WATCH_AND_REPORTS = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]


def test_rule_20_a_missing_pause_refuses_and_is_named(refused):
    assert refused(**{READ_PAUSE.name: None}) == (f"{READ_PAUSE.name}: it's missing",)


@pytest.mark.parametrize("value", ["-1", str(READ_PAUSE_HIGHEST + 1), "1.5", '"30"'])
def test_rule_20_a_pause_out_of_its_range_refuses_and_is_named(refused, value):
    (problem,) = refused(**{READ_PAUSE.name: value})
    assert problem.startswith(f"{READ_PAUSE.name}: ")
    assert value not in problem


@pytest.mark.parametrize("value", [0, READ_PAUSE_HIGHEST])
def test_rule_20_a_pause_at_its_ends_reads(read, value):
    assert read(**{READ_PAUSE.name: str(value)}).value_of(READ_PAUSE) == value


@pytest.mark.parametrize("limit", [RELEASES, WATCH_AND_REPORTS], ids=lambda s: s.name)
def test_rule_20_a_pause_whose_tries_reach_a_stages_limit_refuses_naming_both(refused, limit):
    changes = {READ_PAUSE.name: "100", limit.name: str(TRIES * 100), WAIT.name: "0"}
    (problem,) = refused(**changes)
    assert problem.startswith(f"{READ_PAUSE.name}: ")
    assert limit.name in problem
    assert str(TRIES * 100) not in problem


@pytest.mark.parametrize("limit", [RELEASES, WATCH_AND_REPORTS], ids=lambda s: s.name)
def test_rule_20_a_pause_whose_tries_are_just_below_a_stages_limit_reads(read, limit):
    changes = {READ_PAUSE.name: "100", limit.name: str(TRIES * 100 + 1), WAIT.name: "0"}
    assert read(**changes).value_of(READ_PAUSE) == 100


def test_rule_20_watch_and_reports_wait_and_its_tries_reaching_its_limit_refuse(refused):
    # The wait and the tries each fit alone; together they reach Watch and report's limit.
    changes = {READ_PAUSE.name: "30", WAIT.name: "250", WATCH_AND_REPORTS.name: "340"}
    (problem,) = refused(**changes)
    assert problem.startswith(f"{READ_PAUSE.name}: ")
    assert WAIT.name in problem and WATCH_AND_REPORTS.name in problem
