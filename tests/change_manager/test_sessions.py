"""Change Manager's sessions: each holds a person's login token and when it ends, by an injected
wall clock, and nothing else. A session ends at the token's expiry or `LONGEST_SECONDS` after it
began, whichever is earlier; at `MOST`, once the ended ones are dropped, a new one is refused."""

import secrets
import threading

import pytest

from sds.change_manager.sessions import LONGEST_SECONDS, MOST, Sessions
from sds.identity_and_secrets.values import SecretValue

NOW = 1_800_000_000


@pytest.fixture
def clock(wall_clock):
    wall_clock.now = float(NOW)
    return wall_clock


@pytest.fixture
def sessions(clock):
    return Sessions(clock)


def made_up_token():
    return SecretValue(f"made-up-token-{secrets.token_hex(16)}")


def test_a_begun_session_holds_its_token_until_it_ends(sessions):
    token = made_up_token()
    session_id = sessions.begin(token, NOW + 300)
    assert type(session_id) is str
    assert sessions.token_of(session_id) == token
    assert sessions.seconds_left(session_id) == 300


def test_each_session_has_its_own_id(sessions):
    token = made_up_token()
    ids = {sessions.begin(token, NOW + 300) for _ in range(20)}
    assert len(ids) == 20
    assert all(len(one) >= 43 for one in ids)


def test_a_session_ends_exactly_at_the_tokens_expiry(sessions, clock):
    session_id = sessions.begin(made_up_token(), NOW + 300)
    clock.now = NOW + 299.5
    assert sessions.token_of(session_id) is not None
    assert sessions.seconds_left(session_id) == 0
    clock.now = NOW + 300
    assert sessions.token_of(session_id) is None
    assert sessions.seconds_left(session_id) is None


def test_a_session_lasts_no_longer_than_the_longest(sessions, clock):
    session_id = sessions.begin(made_up_token(), NOW + LONGEST_SECONDS * 2)
    assert sessions.seconds_left(session_id) == LONGEST_SECONDS
    clock.now = NOW + LONGEST_SECONDS
    assert sessions.token_of(session_id) is None


@pytest.mark.parametrize("expires_at", [NOW, NOW - 1, NOW + 1])
def test_a_token_with_less_than_a_whole_second_left_begins_no_session(sessions, clock, expires_at):
    clock.now = NOW + 0.5
    assert sessions.begin(made_up_token(), expires_at) is None
    assert len(sessions) == 0


def test_an_ended_session_is_gone(sessions):
    token = made_up_token()
    session_id = sessions.begin(token, NOW + 300)
    other = sessions.begin(token, NOW + 300)
    sessions.end(session_id)
    assert sessions.token_of(session_id) is None
    assert sessions.seconds_left(session_id) is None
    assert sessions.token_of(other) == token


@pytest.mark.parametrize("session_id", [None, 42, b"an-id", "", "made-up-unknown-id"])
def test_an_id_thats_not_held_gives_none_and_ends_nothing(sessions, session_id):
    held = sessions.begin(made_up_token(), NOW + 300)
    assert sessions.token_of(session_id) is None
    assert sessions.seconds_left(session_id) is None
    sessions.end(session_id)
    assert sessions.token_of(held) is not None


def test_at_the_most_a_new_session_is_refused(sessions):
    token = made_up_token()
    held = [sessions.begin(token, NOW + 300) for _ in range(MOST)]
    assert None not in held
    assert sessions.begin(token, NOW + 300) is None
    assert all(sessions.token_of(one) == token for one in held)


def test_at_the_most_the_ended_ones_are_dropped_first(sessions, clock):
    token = made_up_token()
    for _ in range(MOST):
        sessions.begin(token, NOW + 10)
    clock.now = NOW + 10
    assert sessions.begin(token, NOW + 300) is not None
    assert len(sessions) == 1


def test_begins_from_many_threads_never_pass_the_most(sessions):
    token = made_up_token()
    given = []
    gate = threading.Barrier(8)

    def begin_many():
        gate.wait()
        given.extend(sessions.begin(token, NOW + 300) for _ in range(MOST // 4))

    threads = [threading.Thread(target=begin_many) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    held = [one for one in given if one is not None]
    assert len(held) == MOST
    assert len(set(held)) == MOST
    assert len(sessions) == MOST


def test_no_repr_holds_an_id_or_a_token(sessions):
    token = made_up_token()
    session_id = sessions.begin(token, NOW + 300)
    shown = repr(sessions) + str(sessions)
    assert session_id not in shown
    assert token.reveal() not in shown
