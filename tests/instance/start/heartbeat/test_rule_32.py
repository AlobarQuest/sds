"""Rules 20 and 32 for the heartbeat's settings: each may be left out and then has its default, one
given narrows the code's range and never widens it, and a bad one refuses the start, naming it."""

import pytest

from sds.instance.heartbeat_settings import (
    ALERT_PATH_TIME_LIMIT,
    HEARTBEAT_EVERY,
    HEARTBEAT_SETTINGS,
    LANE_TIME_LIMIT,
    PASS_TIME_LIMIT,
)

RANGES = {
    HEARTBEAT_EVERY: (30, 300, 60),
    PASS_TIME_LIMIT: (60, 3600, 900),
    LANE_TIME_LIMIT: (60, 21600, 1800),
    ALERT_PATH_TIME_LIMIT: (60, 3600, 900),
}


def test_rule_32_every_heartbeat_setting_is_judged_here():
    assert tuple(RANGES) == HEARTBEAT_SETTINGS


@pytest.mark.parametrize("setting", RANGES, ids=lambda each: each.name)
def test_rule_32_a_heartbeat_setting_only_narrows(read, refused, setting):
    lowest, highest, default = RANGES[setting]
    assert read().value_of(setting) == default
    for value in (lowest, highest):
        assert read(**{setting.name: str(value)}).value_of(setting) == value
    for value in (0, lowest - 1, highest + 1, "1.5", '"60"'):
        (problem,) = refused(**{setting.name: str(value)})
        assert problem.startswith(f"{setting.name}: ")
