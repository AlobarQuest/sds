"""Rule 20 for the stages' time limits: the instance's start reads each, and a missing or bad value
refuses, naming it; a wait not below Watch and report's time limit refuses, naming both."""

import pytest

from sds.make.launch_settings import INSTALL_TIME_LIMIT
from sds.orchestrator.limit_settings import SEVEN_DAYS, TIME_LIMIT_SETTING_OF, TIME_LIMIT_SETTINGS
from sds.orchestrator.stages import Stage
from sds.watch_and_report.wait import WAIT

WATCH_AND_REPORTS = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]

# Distinctive, so a test can show a refusal doesn't repeat it.
MARKER = 7_291_473


def test_rule_20_each_stages_setting_is_named_for_its_stage():
    names = [setting.name for setting in TIME_LIMIT_SETTINGS]
    assert names == [
        "intake_time_limit",
        "propose_time_limit",
        "decide_time_limit",
        "make_time_limit",
        "verify_time_limit",
        "release_time_limit",
        "watch_and_report_time_limit",
    ]
    for stage, setting in TIME_LIMIT_SETTING_OF.items():
        assert stage.value in setting.meaning
        assert "alert" in setting.meaning


@pytest.mark.parametrize("setting", TIME_LIMIT_SETTINGS, ids=lambda s: s.name)
def test_rule_20_a_missing_time_limit_refuses_and_is_named(refused, setting):
    assert refused(**{setting.name: None}) == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize("setting", TIME_LIMIT_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("value", ["0", "-1", "1.5", '"600"', str(SEVEN_DAYS + 1), str(MARKER)])
def test_rule_20_a_time_limit_that_isnt_allowed_refuses_and_is_named(refused, setting, value):
    (problem,) = refused(**{setting.name: value})
    assert problem.startswith(f"{setting.name}: ")
    assert str(MARKER) not in problem
    assert str(SEVEN_DAYS + 1) not in problem


@pytest.mark.parametrize("setting", TIME_LIMIT_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("value", [1, SEVEN_DAYS])
def test_rule_20_a_time_limit_at_its_ends_reads(read, setting, value):
    changes = {setting.name: str(value)}
    if setting is WATCH_AND_REPORTS:
        changes[WAIT.name] = "0"
    assert read(**changes).value_of(setting) == value


@pytest.mark.parametrize("wait", [7_291, 7_292, 86_400])
def test_rule_20_a_wait_not_below_watch_and_reports_limit_refuses_and_names_both(refused, wait):
    (problem,) = refused(**{WATCH_AND_REPORTS.name: "7291", WAIT.name: str(wait)})
    assert problem.startswith(f"{WAIT.name}: ")
    assert WATCH_AND_REPORTS.name in problem
    assert "7291" not in problem
    assert str(wait) not in problem


def test_rule_20_a_wait_just_below_watch_and_reports_limit_reads(read):
    settings = read(**{WATCH_AND_REPORTS.name: "7291", WAIT.name: "7290"})
    assert settings.value_of(WAIT) == 7_290
    assert settings.value_of(WATCH_AND_REPORTS) == 7_291


def test_rule_20_the_waits_refusal_comes_after_the_installs(refused):
    problems = refused(
        **{INSTALL_TIME_LIMIT.name: "1800", WATCH_AND_REPORTS.name: "600", WAIT.name: "600"}
    )
    assert len(problems) == 2
    assert problems[0].startswith(f"{INSTALL_TIME_LIMIT.name}: ")
    assert problems[1].startswith(f"{WAIT.name}: ")


def test_rule_20_a_bad_watch_and_report_limit_stops_the_wait_check(refused):
    problems = refused(**{WATCH_AND_REPORTS.name: "0", WAIT.name: "600"})
    assert problems == (problems[0],)
    assert problems[0].startswith(f"{WATCH_AND_REPORTS.name}: ")
