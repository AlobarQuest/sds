"""Rule 32 for how long a held change waits before it's raised again: the setting narrows the
code's range and never widens it, and one that can't be read refuses."""

from datetime import timedelta

import pytest

from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER, THIRTY_DAYS, check_period


def test_rule_32_the_settings_range_is_the_codes():
    assert (RAISE_HELD_AGAIN_AFTER.lowest, RAISE_HELD_AGAIN_AFTER.highest) == (60, THIRTY_DAYS)
    assert RAISE_HELD_AGAIN_AFTER.zero_allowed is False


@pytest.mark.parametrize("value", [60, 3600, THIRTY_DAYS])
def test_rule_32_a_period_inside_the_range_is_taken(value):
    assert check_period(value) == timedelta(seconds=value)


@pytest.mark.parametrize("value", [0, 59, THIRTY_DAYS + 1, -60, 60.0, "600", True, None])
def test_rule_32_a_period_outside_the_range_is_refused_by_name(value):
    with pytest.raises(ValueError, match=RAISE_HELD_AGAIN_AFTER.name):
        check_period(value)


@pytest.mark.parametrize("text", ["[60]", "true", '"sixty"', "{}"])
def test_rule_32_a_period_that_cant_be_read_refuses(refused, text):
    (problem,) = refused(**{RAISE_HELD_AGAIN_AFTER.name: text})
    assert problem.startswith(f"{RAISE_HELD_AGAIN_AFTER.name}: ")
