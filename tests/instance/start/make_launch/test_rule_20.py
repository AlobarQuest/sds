"""Rule 20 for Make's launch settings: the instance's start reads each, and a missing or bad value
refuses, naming it; an install limit not below the launch limit refuses, naming both."""

import pytest

from sds.identity_and_secrets.login_settings import LOGIN, WARDENS_LOGIN
from sds.make.launch_settings import (
    INSTALL_TIME_LIMIT,
    LAUNCH_CPU,
    LAUNCH_MEMORY,
    LAUNCH_SETTINGS,
    LAUNCH_TIME_LIMIT,
)

# Distinctive, so a test can show a refusal doesn't repeat it.
MARKER = 7_291_473


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
def test_rule_20_a_missing_launch_setting_refuses_and_is_named(refused, setting):
    assert refused(**{setting.name: None}) == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("value", ["0", "-1", "1.5", '"600"', str(MARKER)])
def test_rule_20_a_launch_setting_that_isnt_allowed_refuses_and_is_named(refused, setting, value):
    (problem,) = refused(**{setting.name: value})
    assert problem.startswith(f"{setting.name}: ")
    assert str(MARKER) not in problem


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
def test_rule_20_a_launch_setting_over_the_contracts_bound_refuses_and_is_named(refused, setting):
    (problem,) = refused(**{setting.name: str(setting.highest + 1)})
    assert problem.startswith(f"{setting.name}: ")


@pytest.mark.parametrize("setting", [LAUNCH_CPU, LAUNCH_MEMORY], ids=lambda s: s.name)
@pytest.mark.parametrize("end", ["lowest", "highest"])
def test_rule_20_a_launch_share_at_its_ends_reads(read, setting, end):
    value = getattr(setting, end)
    assert read(**{setting.name: str(value)}).value_of(setting) == value


@pytest.mark.parametrize("install", [1_800, 1_801, LAUNCH_TIME_LIMIT.highest])
def test_rule_20_an_install_limit_not_below_the_launch_limit_refuses_and_names_both(
    refused, install
):
    problems = refused(**{LAUNCH_TIME_LIMIT.name: "1800", INSTALL_TIME_LIMIT.name: str(install)})
    (problem,) = problems
    assert problem.startswith(f"{INSTALL_TIME_LIMIT.name}: ")
    assert LAUNCH_TIME_LIMIT.name in problem
    assert "1800" not in problem
    assert str(install) not in problem


def test_rule_20_an_install_limit_just_below_the_launch_limit_reads(read):
    settings = read(**{LAUNCH_TIME_LIMIT.name: "1800", INSTALL_TIME_LIMIT.name: "1799"})
    assert settings.value_of(INSTALL_TIME_LIMIT) == 1_799
    assert settings.value_of(LAUNCH_TIME_LIMIT) == 1_800


def test_rule_20_the_install_limits_refusal_comes_after_the_logins(refused):
    problems = refused(
        **{
            WARDENS_LOGIN.name: '"made-up-login"',
            LOGIN.name: '"made-up-login"',
            INSTALL_TIME_LIMIT.name: "1800",
        }
    )
    assert len(problems) == 2
    assert problems[0].startswith(f"{WARDENS_LOGIN.name}: ")
    assert problems[1].startswith(f"{INSTALL_TIME_LIMIT.name}: ")


def test_rule_20_a_bad_launch_limit_stops_the_install_check(refused):
    problems = refused(**{LAUNCH_TIME_LIMIT.name: "0", INSTALL_TIME_LIMIT.name: "600"})
    assert len(problems) == 1
    assert problems[0].startswith(f"{LAUNCH_TIME_LIMIT.name}: ")
