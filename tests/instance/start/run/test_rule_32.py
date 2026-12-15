"""Rule 32 for the runner's settings: each narrows the code's range and never widens it."""

import pytest

from sds.instance.run_settings import (
    INSTANCE_NAME,
    MODEL_ATTEMPTS,
    MODEL_COST,
    PASS_EVERY,
    READ_TIMEOUT,
)


@pytest.mark.parametrize(
    ("setting", "outside"),
    [
        (PASS_EVERY, ["4", "3601", "0"]),
        (MODEL_ATTEMPTS, ["0", "21"]),
        (MODEL_COST, ["-1", "1000001"]),
        (READ_TIMEOUT, ["0", "121"]),
        (INSTANCE_NAME, ['""', '"has space"', f'"{"a" * 61}"']),
    ],
    ids=lambda each: getattr(each, "name", ""),
)
def test_rule_32_a_value_outside_the_codes_range_refuses(refused, setting, outside):
    for value in outside:
        (problem,) = refused(**{setting.name: value})
        assert problem.startswith(f"{setting.name}: it's outside what the code allows")


def test_rule_32_a_model_cost_of_zero_narrows_to_no_model_spend(read):
    assert read(**{MODEL_COST.name: "0"}).value_of(MODEL_COST) == 0
