"""Rule 32 for the stages' time limits: each narrows to at most seven days and never widens it, and
one that can't be read refuses."""

from datetime import timedelta

import pytest

from sds.orchestrator.limit_settings import (
    SEVEN_DAYS,
    TIME_LIMIT_SETTING_OF,
    check_time_limit,
)
from sds.orchestrator.stages import Stage

MARKER = 7_291_473


def test_rule_32_the_ceiling_is_seven_days():
    assert SEVEN_DAYS == 7 * 24 * 60 * 60


@pytest.mark.parametrize("stage", Stage, ids=lambda s: s.name)
def test_rule_32_each_time_limits_range_is_one_second_to_the_ceiling(stage):
    setting = TIME_LIMIT_SETTING_OF[stage]
    assert (setting.lowest, setting.highest) == (1, SEVEN_DAYS)
    assert setting.zero_allowed is False


@pytest.mark.parametrize("stage", Stage, ids=lambda s: s.name)
@pytest.mark.parametrize("value", [1, 3_600, SEVEN_DAYS])
def test_rule_32_a_value_inside_the_range_is_taken_as_seconds(stage, value):
    assert check_time_limit(stage, value) == timedelta(seconds=value)


@pytest.mark.parametrize("stage", Stage, ids=lambda s: s.name)
@pytest.mark.parametrize("value", [0, -1, 1.0, "600", True, None, SEVEN_DAYS + 1, MARKER])
def test_rule_32_a_value_the_setting_doesnt_allow_is_refused_by_name(stage, value):
    with pytest.raises(ValueError, match=f"^{TIME_LIMIT_SETTING_OF[stage].name}: ") as refusal:
        check_time_limit(stage, value)
    assert str(MARKER) not in str(refusal.value)
    assert str(SEVEN_DAYS + 1) not in str(refusal.value)


@pytest.mark.parametrize("stage", Stage, ids=lambda s: s.name)
@pytest.mark.parametrize("text", ["[60]", "true", '"sixty"', "{}"])
def test_rule_32_a_time_limit_that_cant_be_read_refuses(refused, stage, text):
    setting = TIME_LIMIT_SETTING_OF[stage]
    (problem,) = refused(**{setting.name: text})
    assert problem.startswith(f"{setting.name}: ")
