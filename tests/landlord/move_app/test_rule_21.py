"""Rule 21: a move and a put-back that were killed anywhere are finished by running them again, and
neither ever deploys another commit than the one that ran."""

from itertools import count

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT
from tests.landlord.move_app.conftest import OURS, PIN, SHARED, Killed, moving_landlord
from tests.landlord.take_over.conftest import APPS

# As many acts and writes as the longer of the two has, and more.
MOST = 20


def _each_kill(tmp_path, monkeypatch, prepare, act):
    """A server for each act and write that `act` does, on which it was killed just after it."""
    for after in count(1):
        assert after < MOST
        with moving_landlord(tmp_path / f"killed-after-{after}", monkeypatch) as moving:
            prepare(moving)
            moving.hand.killed_after = after
            try:
                act(moving)
            except Killed:
                moving.hand.killed_after = None
                yield moving
                continue
            return


def _is_moved(moving):
    assert moving.record()["state"] == "moved"
    assert (moving.apps, moving.databases) == ([(OURS,)], {OURS})
    assert len(moving.created()) == 2


def _is_back(moving):
    assert moving.record()["state"] == "put_back"
    assert (moving.apps, moving.databases, moving.created()) == ([(SHARED,)], {SHARED}, {})
    assert moving.coolify.replies[APPS]["git_commit_sha"] == PIN


def test_rule_21_a_move_killed_after_any_act_is_finished_by_running_it_again(tmp_path, monkeypatch):
    killed = 0
    for moving in _each_kill(tmp_path, monkeypatch, lambda moving: None, lambda m: m.move()):
        killed += 1
        result = moving.move()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_moved(moving)
        assert moving.coolify.deployed == [COMMIT]
    assert killed == 7


def test_rule_21_a_put_back_killed_after_any_act_is_finished_by_running_it_again(
    tmp_path, monkeypatch
):
    killed = 0
    for moving in _each_kill(tmp_path, monkeypatch, lambda m: m.moved(), lambda m: m.put_back()):
        killed += 1
        result = moving.put_back()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_back(moving)
        assert moving.coolify.deployed == [COMMIT, COMMIT]
    assert killed == 9


def test_rule_21_a_move_killed_after_any_act_can_be_put_back_instead(tmp_path, monkeypatch):
    for moving in _each_kill(tmp_path, monkeypatch, lambda moving: None, lambda m: m.move()):
        result = moving.put_back()
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        _is_back(moving)
        assert set(moving.coolify.deployed) <= {COMMIT}


@pytest.mark.parametrize("waits", range(8))
def test_rule_21_a_move_killed_while_it_waits_is_finished_by_running_it_again(moving, waits):
    def killed():
        raise Killed

    moving.then += [lambda: None] * waits + [killed]
    try:
        moving.move()
    except Killed:
        assert moving.move().answer is Answer.PASSED
    _is_moved(moving)
    assert moving.coolify.deployed == [COMMIT]


def test_rule_21_each_run_again_once_its_done_does_nothing(moving):
    moving.moved()
    assert moving.move().answer is Answer.PASSED
    assert moving.hand.did == []
    assert moving.put_back().answer is Answer.PASSED
    moving.hand.did.clear()
    assert moving.put_back().answer is Answer.PASSED
    assert moving.hand.did == []


def test_rule_21_a_second_run_at_the_same_time_does_nothing(moving):
    second = []
    moving.then.append(lambda: second.append(moving.put_back()))
    assert moving.move().answer is Answer.PASSED
    [result] = second
    assert result.answer is Answer.COULDNT_CHECK
    assert "another one is running" in result.reason


def test_rule_21_an_app_that_changed_since_it_was_prepared_is_never_deployed(moving):
    moving.hand.killed_after = 1
    with pytest.raises(Killed):
        moving.move()
    [old] = [i for i, each in moving.docker.hosted.items() if each.image.endswith(COMMIT)]
    moving.runs_as(old, image=f"{moving.docker.hosted[old].image[:-40]}{'89' * 20}")
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "another commit than when the move was prepared" in result.reason
    assert moving.coolify.deployed == []
