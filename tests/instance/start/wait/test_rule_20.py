"""Rule 20 for Watch and report's wait: the instance's start reads it, and a missing or bad value
refuses, naming it."""

import pytest

from sds.watch_and_report.wait import A_DAY, WAIT


def test_rule_20_a_missing_wait_refuses_and_is_named(refused):
    assert refused(**{WAIT.name: None}) == (f"{WAIT.name}: it's missing",)


@pytest.mark.parametrize("value", ["-1", str(A_DAY + 1), "1.5", '"600"'])
def test_rule_20_a_wait_out_of_its_range_refuses_and_is_named(refused, value):
    (problem,) = refused(**{WAIT.name: value})
    assert problem.startswith(f"{WAIT.name}: ")
    assert value not in problem


@pytest.mark.parametrize("value", ["0", str(A_DAY)])
def test_rule_20_a_wait_at_its_ends_reads(read, value):
    assert read(**{WAIT.name: value}).value_of(WAIT) == int(value)
