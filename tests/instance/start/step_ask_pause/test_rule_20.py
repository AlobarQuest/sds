"""Rule 20 for the pause before each later ask of a step still running at Make: the instance's start
reads it, and a missing value, one past its ceiling, or one whose pauses don't fit below Make's time
limit, or with the install's below the launch's, refuses, naming it (rule 32)."""

import pytest

from sds.make.launch_settings import INSTALL_TIME_LIMIT, LAUNCH_TIME_LIMIT
from sds.make.step_ask_pause import STEP_ASK_PAUSE, STEP_ASK_PAUSE_HIGHEST
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES

MAKES = TIME_LIMIT_SETTING_OF[Stage.MAKE]
# The install and the round's write are each asked again, and each try of a later ask waits.
PAUSES = 2 * TRIES


def test_rule_20_a_missing_pause_refuses_and_is_named(refused):
    assert refused(**{STEP_ASK_PAUSE.name: None}) == (f"{STEP_ASK_PAUSE.name}: it's missing",)


@pytest.mark.parametrize("value", ["-1", str(STEP_ASK_PAUSE_HIGHEST + 1), "1.5", '"30"'])
def test_rule_20_a_pause_out_of_its_range_refuses_and_is_named(refused, value):
    (problem,) = refused(**{STEP_ASK_PAUSE.name: value})
    assert problem.startswith(f"{STEP_ASK_PAUSE.name}: ")
    assert value not in problem


@pytest.mark.parametrize("value", [0, STEP_ASK_PAUSE_HIGHEST])
def test_rule_20_a_pause_at_its_ends_reads(read, value):
    # A launch long enough for the longest pauses after its install.
    settings = read(**{STEP_ASK_PAUSE.name: str(value), LAUNCH_TIME_LIMIT.name: "3600"})
    assert settings.value_of(STEP_ASK_PAUSE) == value


def test_rule_20_a_pause_whose_tries_reach_makes_limit_refuses_naming_both(refused):
    limit = PAUSES * 100
    (problem,) = refused(**{STEP_ASK_PAUSE.name: "100", MAKES.name: str(limit)})
    assert problem.startswith(f"{STEP_ASK_PAUSE.name}: ")
    assert MAKES.name in problem
    assert str(limit) not in problem


def test_rule_20_a_pause_whose_tries_are_just_below_makes_limit_reads(read):
    limit = PAUSES * 100 + 1
    settings = read(**{STEP_ASK_PAUSE.name: "100", MAKES.name: str(limit)})
    assert settings.value_of(STEP_ASK_PAUSE) == 100


def test_rule_20_a_pause_that_outlasts_the_launch_after_its_install_refuses_naming_both(refused):
    launch = 600 + PAUSES * 100
    limits = {INSTALL_TIME_LIMIT.name: "600", LAUNCH_TIME_LIMIT.name: str(launch)}
    (problem,) = refused(**{STEP_ASK_PAUSE.name: "100"}, **limits)
    assert problem.startswith(f"{STEP_ASK_PAUSE.name}: ")
    assert LAUNCH_TIME_LIMIT.name in problem
    assert INSTALL_TIME_LIMIT.name in problem


def test_rule_20_a_pause_that_ends_just_before_the_launch_does_reads(read):
    limits = {INSTALL_TIME_LIMIT.name: "600", LAUNCH_TIME_LIMIT.name: str(601 + PAUSES * 100)}
    assert read(**{STEP_ASK_PAUSE.name: "100"}, **limits).value_of(STEP_ASK_PAUSE) == 100


def test_rule_20_an_install_limit_not_below_the_launchs_is_said_once(refused):
    limits = {INSTALL_TIME_LIMIT.name: "600", LAUNCH_TIME_LIMIT.name: "600"}
    (problem,) = refused(**{STEP_ASK_PAUSE.name: "100"}, **limits)
    assert problem.startswith(f"{INSTALL_TIME_LIMIT.name}: ")
