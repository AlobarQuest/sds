"""A call's tries in this round: the latest try's reply, and the next try's name, up to `TRIES`."""

import pytest

from sds.orchestrator.this_round import TRIES, tries, try_name
from tests.orchestrator.asking_again.conftest import (
    NAME,
    answered,
    called,
    given,
    replied,
)


def test_the_first_try_keeps_the_calls_name():
    assert try_name(NAME, 1) == NAME


def test_each_try_has_its_own_name():
    names = [try_name(NAME, number) for number in range(1, TRIES + 1)]
    assert len(set(names)) == TRIES
    assert all(NAME in name for name in names)


def test_three_tries():
    assert TRIES == 3


@pytest.mark.parametrize("number", [0, TRIES + 1])
def test_a_try_outside_the_tries_has_no_name(number):
    with pytest.raises(ValueError, match="a try is numbered"):
        try_name(NAME, number)


def test_with_no_try_the_next_is_the_first():
    tried = tries(given(), NAME)
    assert tried.replied is None
    assert tried.next_name == NAME


def test_a_first_try_with_no_reply_is_asked_again_by_the_same_name():
    tried = tries(given(called(1)), NAME)
    assert (tried.replied, tried.next_name) == (None, NAME)


def test_the_latest_reply_is_the_latest_tries():
    entries = answered(1, 2)
    tried = tries(given(*entries), NAME)
    assert tried.replied == entries[-1]
    assert tried.next_name == try_name(NAME, 3)


def test_a_reply_of_another_name_is_no_try():
    tried = tries(given(replied(1, name="another read")), NAME)
    assert tried.replied is None


@pytest.mark.parametrize("couldnt", [True, False])
def test_asked_again_only_for_the_modules_own_couldnt_check(couldnt):
    tried = tries(given(*answered(1)), NAME)
    assert tried.asked_again(couldnt) == (try_name(NAME, 2) if couldnt else None)


def test_never_asked_again_once_the_tries_are_used():
    tried = tries(given(*answered(*range(1, TRIES + 1))), NAME)
    assert tried.replied is not None
    assert tried.replied.name == try_name(NAME, TRIES)
    assert tried.asked_again(True) is None


def test_nothing_is_asked_again_before_a_reply():
    assert tries(given(), NAME).asked_again(True) is None
