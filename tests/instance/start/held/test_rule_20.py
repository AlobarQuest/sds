"""Rule 20 for how long a held change waits before it's raised to the Warden again: the instance's
start reads it, and a missing or bad value refuses, naming it."""

import pytest

from sds.instance.held_reraise import RAISE_HELD_AGAIN_AFTER, THIRTY_DAYS


def test_rule_20_a_missing_period_refuses_and_is_named(refused):
    name = RAISE_HELD_AGAIN_AFTER.name
    assert refused(**{name: None}) == (f"{name}: it's missing",)


@pytest.mark.parametrize("value", ["0", "59", "-60", str(THIRTY_DAYS + 1), "60.5", '"600"'])
def test_rule_20_a_period_that_isnt_allowed_refuses_and_is_named(refused, value):
    (problem,) = refused(**{RAISE_HELD_AGAIN_AFTER.name: value})
    assert problem.startswith(f"{RAISE_HELD_AGAIN_AFTER.name}: ")


@pytest.mark.parametrize("value", ["60", str(THIRTY_DAYS)])
def test_rule_20_a_period_at_its_ends_reads(read, value):
    assert read(**{RAISE_HELD_AGAIN_AFTER.name: value}).value_of(RAISE_HELD_AGAIN_AFTER) == int(
        value
    )
