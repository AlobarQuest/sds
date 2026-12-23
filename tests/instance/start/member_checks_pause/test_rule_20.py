"""Rule 20 for the pause before each try of Verify's member's checks read: the instance's start
reads it, and a missing value, one past its ceiling, or one whose tries don't fit below Verify's
time limit or Watch and report's refuses, naming it."""

import pytest

from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.verify.member_checks_pause import MEMBER_CHECKS_PAUSE, MEMBER_CHECKS_PAUSE_HIGHEST
from sds.watch_and_report.wait import WAIT

VERIFYS = TIME_LIMIT_SETTING_OF[Stage.VERIFY]
WATCH_AND_REPORTS = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]


def test_rule_20_a_missing_pause_refuses_and_is_named(refused):
    assert refused(**{MEMBER_CHECKS_PAUSE.name: None}) == (
        f"{MEMBER_CHECKS_PAUSE.name}: it's missing",
    )


@pytest.mark.parametrize("value", ["-1", str(MEMBER_CHECKS_PAUSE_HIGHEST + 1), "1.5", '"30"'])
def test_rule_20_a_pause_out_of_its_range_refuses_and_is_named(refused, value):
    (problem,) = refused(**{MEMBER_CHECKS_PAUSE.name: value})
    assert problem.startswith(f"{MEMBER_CHECKS_PAUSE.name}: ")
    assert value not in problem


@pytest.mark.parametrize("value", [0, MEMBER_CHECKS_PAUSE_HIGHEST])
def test_rule_20_a_pause_at_its_ends_reads(read, value):
    settings = read(**{MEMBER_CHECKS_PAUSE.name: str(value)})
    assert settings.value_of(MEMBER_CHECKS_PAUSE) == value


def test_rule_20_a_pause_whose_tries_reach_verifys_limit_refuses_naming_both(refused):
    (problem,) = refused(**{MEMBER_CHECKS_PAUSE.name: "100", VERIFYS.name: str(TRIES * 100)})
    assert problem.startswith(f"{MEMBER_CHECKS_PAUSE.name}: ")
    assert VERIFYS.name in problem
    assert str(TRIES * 100) not in problem


def test_rule_20_a_pause_whose_tries_are_just_below_verifys_limit_reads(read):
    settings = read(**{MEMBER_CHECKS_PAUSE.name: "100", VERIFYS.name: str(TRIES * 100 + 1)})
    assert settings.value_of(MEMBER_CHECKS_PAUSE) == 100


def test_rule_20_a_pause_whose_tries_reach_watch_and_reports_limit_refuses_naming_both(refused):
    limit = {WATCH_AND_REPORTS.name: str(TRIES * 100), WAIT.name: "1"}
    (problem,) = refused(**{MEMBER_CHECKS_PAUSE.name: "100"}, **limit)
    assert problem.startswith(f"{MEMBER_CHECKS_PAUSE.name}: ")
    assert WATCH_AND_REPORTS.name in problem
