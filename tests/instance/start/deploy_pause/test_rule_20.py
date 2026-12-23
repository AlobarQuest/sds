"""Rule 20 for the pause before each later try of a deploy ask: the instance's start reads it, and a
missing value, one past its ceiling, or one whose tries, with the running-commit read's, don't fit
below Release's time limit, or whose tries don't fit below Watch and report's, refuses, naming it
(rule 32)."""

import pytest

from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.release.deploy_pause import DEPLOY_PAUSE, DEPLOY_PAUSE_HIGHEST
from sds.watch_and_report.read_pause import READ_PAUSE
from sds.watch_and_report.wait import WAIT

RELEASES = TIME_LIMIT_SETTING_OF[Stage.RELEASE]
WATCH_AND_REPORTS = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]
# The deploy pauses before each try after the first; the running-commit read before every try.
DEPLOY_PAUSES = TRIES - 1


def test_rule_20_a_missing_pause_refuses_and_is_named(refused):
    assert refused(**{DEPLOY_PAUSE.name: None}) == (f"{DEPLOY_PAUSE.name}: it's missing",)


@pytest.mark.parametrize("value", ["-1", str(DEPLOY_PAUSE_HIGHEST + 1), "1.5", '"30"'])
def test_rule_20_a_pause_out_of_its_range_refuses_and_is_named(refused, value):
    (problem,) = refused(**{DEPLOY_PAUSE.name: value})
    assert problem.startswith(f"{DEPLOY_PAUSE.name}: ")
    assert value not in problem


@pytest.mark.parametrize("value", [0, DEPLOY_PAUSE_HIGHEST])
def test_rule_20_a_pause_at_its_ends_reads(read, value):
    settings = read(**{DEPLOY_PAUSE.name: str(value)})
    assert settings.value_of(DEPLOY_PAUSE) == value


def test_rule_20_a_pause_whose_tries_reach_releases_limit_refuses_naming_both(refused):
    limit = DEPLOY_PAUSES * 100
    (problem,) = refused(**{DEPLOY_PAUSE.name: "100", RELEASES.name: str(limit)})
    assert problem.startswith(f"{DEPLOY_PAUSE.name}: ")
    assert RELEASES.name in problem
    assert str(limit) not in problem


def test_rule_20_the_reads_pauses_count_toward_releases_limit_too(refused):
    limit = DEPLOY_PAUSES * 100 + TRIES * 10
    (problem,) = refused(
        **{DEPLOY_PAUSE.name: "100", READ_PAUSE.name: "10", RELEASES.name: str(limit)}
    )
    assert problem.startswith(f"{DEPLOY_PAUSE.name}: ")
    assert READ_PAUSE.name in problem
    assert RELEASES.name in problem


def test_rule_20_a_pause_whose_tries_are_just_below_releases_limit_reads(read):
    limit = DEPLOY_PAUSES * 100 + TRIES * 10 + 1
    settings = read(**{DEPLOY_PAUSE.name: "100", READ_PAUSE.name: "10", RELEASES.name: str(limit)})
    assert settings.value_of(DEPLOY_PAUSE) == 100


def test_rule_20_a_pause_whose_tries_reach_watch_and_reports_limit_refuses_naming_both(refused):
    limit = {WATCH_AND_REPORTS.name: str(DEPLOY_PAUSES * 100), WAIT.name: "1"}
    (problem,) = refused(**{DEPLOY_PAUSE.name: "100"}, **limit)
    assert problem.startswith(f"{DEPLOY_PAUSE.name}: ")
    assert WATCH_AND_REPORTS.name in problem
