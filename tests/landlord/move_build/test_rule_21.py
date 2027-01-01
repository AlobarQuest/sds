"""Rule 21: a move to the landlord's build and its way back that were killed anywhere are finished
by running them again. The app is served all the while, and there's one new application."""

from itertools import count

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT
from tests.landlord.move_build.conftest import OLD, VARIABLES, Killed, moving_landlord

# As many changes as the longer of the two makes, and more.
MOST = 25


def _each_kill(tmp_path, monkeypatch, prepare, act):
    """A server for each change that `act` makes, killed just after it."""
    for after in count(1):
        assert after < MOST
        with moving_landlord(tmp_path / f"killed-after-{after}", monkeypatch) as moving:
            prepare(moving)
            moving.hand.killed_after = after
            try:
                act(moving)
            except Killed:
                yield moving
                continue
            return


def _is_moved(moving):
    assert moving.record()["state"] == "moved"
    assert moving.created()["uuid"] == moving.new
    assert (moving.runs_of(OLD), moving.runs_of(moving.new)) == ([], [COMMIT])
    assert moving.coolify.apps[OLD]["fqdn"] is None
    assert moving.values(moving.new) == VARIABLES
    assert moving.built == [COMMIT]


def _is_back(moving):
    assert moving.record()["state"] == "back"
    assert moving.created()["uuid"] == OLD
    assert moving.runs_of(OLD) == [COMMIT]
    assert moving.values(OLD) == VARIABLES
    if moving.new is not None:
        assert moving.runs_of(moving.new) == []
        assert moving.coolify.apps[moving.new]["fqdn"] is None


def test_rule_21_a_move_killed_after_any_change_is_finished_by_running_it_again(
    tmp_path, monkeypatch
):
    last = []
    for moving in _each_kill(tmp_path, monkeypatch, lambda m: None, lambda m: m.move()):
        last.append(moving.hand.did[-1][0])
        assert moving.serving()
        result = moving.move()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_moved(moving)
        assert moving.gaps == []
    assert set(last) == {
        "write",
        "create",
        "variables",
        "change",
        "start",
        "domains",
        "source",
        "record",
        "stop",
    }


def test_rule_21_a_way_back_killed_after_any_change_is_finished_by_running_it_again(
    tmp_path, monkeypatch
):
    last = []
    for moving in _each_kill(tmp_path, monkeypatch, lambda m: m.moved(), lambda m: m.put_back()):
        last.append(moving.hand.did[-1][0])
        assert moving.serving()
        result = moving.put_back()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_back(moving)
        assert moving.gaps == []
    assert set(last) == {"write", "change", "start", "domains", "record", "no source", "stop"}


def test_rule_21_a_move_killed_after_any_change_can_be_taken_back_instead(tmp_path, monkeypatch):
    for moving in _each_kill(tmp_path, monkeypatch, lambda m: None, lambda m: m.move()):
        if not (moving.state / "build-moves").exists():
            continue
        result = moving.put_back()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_back(moving)
        assert moving.gaps == []


@pytest.mark.parametrize("waits", range(5))
def test_rule_21_a_move_killed_while_it_waits_is_finished_by_running_it_again(moving, waits):
    def killed():
        raise Killed

    moving.then = [lambda: None] * waits + [killed]
    with pytest.raises(Killed):
        moving.move()
    assert moving.serving()
    assert moving.move().answer is Answer.PASSED
    _is_moved(moving)
    assert moving.gaps == []


def test_rule_21_a_create_whose_reply_was_lost_is_finished_with_what_was_made(moving):
    moving.coolify.losing_the_create = True
    assert moving.move().answer is Answer.COULDNT_CHECK
    assert moving.record()["new"] is None
    moving.coolify.losing_the_create = False
    assert moving.move().answer is Answer.PASSED
    assert [each[0] for each in moving.hand.did].count("create") == 1
    _is_moved(moving)


def test_rule_21_each_wait_ends_and_says_what_it_waited_for(moving):
    moving.coolify.stuck = True
    result = moving.move()
    assert result.answer is not Answer.PASSED
    assert result.reason.startswith("after 300 seconds, ")
    assert moving.serving() == [OLD]


def test_rule_21_a_move_and_a_way_back_that_are_done_change_nothing_more(moving):
    for act in (moving.move, moving.put_back):
        assert act().answer is Answer.PASSED
        before = moving.everything()
        moving.hand.did.clear()
        assert act().answer is Answer.PASSED
        assert (moving.everything(), moving.hand.did) == (before, [])
