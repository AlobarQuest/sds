"""The sign-ins waiting for the login service to send the person back: each is taken once, none is
given out past its age limit, and at the count limit a new one is refused while nothing is
evicted. Each holds fresh randomness, and no `repr` holds any of it."""

import re

import pytest

from sds.change_manager.pending_sign_ins import MOST, OLDEST_SECONDS

# RFC 7636's unreserved characters, 43 to 128 of them, for a PKCE verifier.
VERIFIER = re.compile(r"[A-Za-z0-9\-._~]{43,128}")


def test_a_sign_in_is_taken_once(pending, clock):
    begun = pending.begin()
    assert begun.started == clock.now
    assert pending.take(begun.state) == begun
    assert pending.take(begun.state) is None


@pytest.mark.parametrize("state", [None, 7, b"state", "", ["state"], {"a": 1}])
def test_a_state_that_isnt_one_takes_nothing(pending, state):
    pending.begin()
    assert pending.take(state) is None
    assert len(pending) == 1


def test_an_unknown_state_takes_nothing_and_leaves_the_rest(pending):
    begun = pending.begin()
    assert pending.take(begun.state + "x") is None
    assert pending.take(begun.state) == begun


def test_a_sign_in_at_its_age_limit_is_given_out(pending, clock):
    begun = pending.begin()
    clock.now += OLDEST_SECONDS
    assert pending.take(begun.state) == begun


def test_a_sign_in_past_its_age_limit_is_dropped_and_never_given_out(pending, clock):
    begun = pending.begin()
    clock.now += OLDEST_SECONDS + 0.001
    assert pending.take(begun.state) is None
    clock.now = begun.started
    assert pending.take(begun.state) is None


def test_at_the_count_limit_a_new_sign_in_is_refused_and_none_is_evicted(pending):
    waiting = [pending.begin() for _ in range(MOST)]
    assert pending.begin() is None
    assert len(pending) == MOST
    assert all(pending.take(begun.state) == begun for begun in waiting)


def test_old_sign_ins_are_dropped_before_the_count_limit_refuses(pending, clock):
    old = [pending.begin() for _ in range(MOST - 1)]
    clock.now += 1
    kept = pending.begin()
    clock.now += OLDEST_SECONDS
    begun = pending.begin()
    assert begun is not None
    assert len(pending) == 2
    assert pending.take(kept.state) == kept
    assert all(pending.take(gone.state) is None for gone in old)


def test_each_sign_in_holds_fresh_randomness(pending):
    begun = [pending.begin() for _ in range(50)]
    values = [value for one in begun for value in (one.state, one.nonce, one.verifier)]
    assert len(set(values)) == len(values)
    for one in begun:
        assert len(one.state) >= 43
        assert len(one.nonce) >= 43
        assert VERIFIER.fullmatch(one.verifier) is not None


def test_no_repr_holds_a_state_nonce_or_verifier(pending):
    begun = pending.begin()
    shown = repr(begun) + str(begun) + repr(pending) + str(pending)
    for value in (begun.state, begun.nonce, begun.verifier):
        assert value not in shown
