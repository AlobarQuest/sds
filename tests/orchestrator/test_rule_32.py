"""Rule 32, the conveyor's part: a value it needs has no default, and a bad one refuses."""

from datetime import timedelta
from typing import Any

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage

LIMITS: dict[Any, Any] = {stage: timedelta(hours=1) for stage in Stage}


@pytest.mark.parametrize("stage", Stage)
def test_rule_32_a_missing_limit_is_refused_and_the_stage_named(stage):
    without = {each: limit for each, limit in LIMITS.items() if each is not stage}
    with pytest.raises(ValueError, match=stage.value):
        TimeLimits(without)


@pytest.mark.parametrize("stage", Stage)
@pytest.mark.parametrize("limit", [None, 60, "1h", timedelta(0), timedelta(seconds=-1)])
def test_rule_32_a_bad_limit_is_refused_and_the_stage_named(stage, limit):
    with pytest.raises(ValueError, match=stage.value):
        TimeLimits(LIMITS | {stage: limit})


def test_rule_32_a_limit_for_something_that_is_not_a_stage_is_refused():
    limits: dict[Any, Any] = {**LIMITS, "Merge": timedelta(hours=1)}
    with pytest.raises(ValueError, match="Merge"):
        TimeLimits(limits)


def test_rule_32_limits_do_not_change_after_they_are_read():
    given = dict(LIMITS)
    limits = TimeLimits(given)
    given[Stage.MAKE] = timedelta(days=1000)
    assert limits.of(Stage.MAKE) == timedelta(hours=1)


@pytest.mark.parametrize("attempts", [None, 0, -1, True, 1.5, "3", float("inf")])
def test_rule_32_bad_attempts_are_refused_and_named(attempts):
    with pytest.raises(ValueError, match="attempts"):
        Budget(attempts=attempts, cost=1)


@pytest.mark.parametrize("cost", [None, -1, True, 1.5, "3", float("nan")])
def test_rule_32_a_bad_cost_is_refused_and_named(cost):
    with pytest.raises(ValueError, match="cost"):
        Budget(attempts=1, cost=cost)


@pytest.mark.parametrize("name", ["budget", "limits"])
def test_rule_32_the_conveyor_refuses_to_start_without_a_value(flow, name):
    setattr(flow, name, None)
    with pytest.raises(ValueError, match=name):
        flow.orchestrator
