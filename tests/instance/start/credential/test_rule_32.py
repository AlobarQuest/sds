"""Rules 20 and 32 for the settings of the lane that puts Change Manager's credential back: each may
be left out and then has its default, one given narrows the code's range and never widens it, and a
bad one refuses the start, naming it."""

import pytest

from sds.instance.credential_settings import (
    CREDENTIAL_CHECK_EVERY,
    CREDENTIAL_CHECK_TIME_LIMIT,
    CREDENTIAL_SETTINGS,
)

RANGES = {
    CREDENTIAL_CHECK_EVERY: (60, 3600, 300),
    CREDENTIAL_CHECK_TIME_LIMIT: (60, 3600, 900),
}


def test_rule_32_every_setting_of_the_lane_is_judged_here():
    assert tuple(RANGES) == CREDENTIAL_SETTINGS


@pytest.mark.parametrize("setting", RANGES, ids=lambda each: each.name)
def test_rule_32_a_setting_of_the_lane_only_narrows(read, refused, setting):
    lowest, highest, default = RANGES[setting]
    assert read().value_of(setting) == default
    for value in (lowest, highest):
        assert read(**{setting.name: str(value)}).value_of(setting) == value
    for value in (0, lowest - 1, highest + 1, "1.5", '"60"'):
        (problem,) = refused(**{setting.name: str(value)})
        assert problem.startswith(f"{setting.name}: ")
