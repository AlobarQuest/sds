"""The count of whole periods since a hold began, the one home of that sum."""

from datetime import timedelta

from sds.instance.held_reraise import periods_held
from tests.instance.conftest import START

EVERY = timedelta(hours=1)


def test_the_count_is_zero_at_the_hold():
    assert periods_held(START, START, EVERY) == 0


def test_the_count_is_zero_just_before_one_period():
    assert periods_held(START, START + EVERY - timedelta(microseconds=1), EVERY) == 0


def test_the_count_is_one_at_one_period_exactly():
    assert periods_held(START, START + EVERY, EVERY) == 1


def test_the_count_is_whole_periods_only():
    assert periods_held(START, START + EVERY * 2.5, EVERY) == 2


def test_a_hold_after_now_counts_zero():
    assert periods_held(START + timedelta(days=1), START, EVERY) == 0
