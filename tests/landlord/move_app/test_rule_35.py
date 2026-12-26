"""Rule 35: the Warden's stop of the client, or one that can't be read, holds the move before it
starts, before each deployment, and before it says the app has moved. Cleared, it goes on."""

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT
from tests.landlord.move_app.conftest import OURS, SHARED

SET = ["stop\n", "clear \n", "", None]


def _is_held(result):
    assert result.answer is Answer.FAILED
    assert "the Warden's stop" in result.reason


@pytest.mark.parametrize("text", SET)
def test_rule_35_the_stop_holds_the_move_before_it_starts(moving, text):
    moving.says(text)
    before = moving.everything()
    _is_held(moving.move())
    assert (moving.everything(), moving.hand.did) == (before, [])


def test_rule_35_an_instance_that_isnt_running_counts_as_stopped(moving):
    moving.docker.containers_["client-a-instance"].started = False
    _is_held(moving.move())
    assert moving.hand.did == []


@pytest.mark.parametrize("text", SET)
def test_rule_35_the_stop_holds_the_moves_deployment(moving, text):
    moving.then.append(lambda: moving.says(text))
    _is_held(moving.move())
    assert (moving.record()["state"], moving.coolify.deployed) == ("moving", [])
    assert (moving.apps, moving.databases) == ([(SHARED,)], {SHARED, OURS})
    moving.says("clear")
    assert moving.move().answer is Answer.PASSED


def test_rule_35_the_stop_holds_moved_and_the_networks_are_still_held(moving):
    moving.then += [lambda: None, lambda: moving.says("stop")]
    _is_held(moving.move())
    assert moving.record()["state"] == "moving"
    assert (moving.apps, moving.databases) == ([(OURS,)], {SHARED, OURS})
    moving.says("clear")
    assert moving.move().answer is Answer.PASSED
    assert moving.coolify.deployed == [COMMIT]


def test_rule_35_the_stop_holds_the_put_backs_deployment(moving):
    moving.moved().says("stop")
    _is_held(moving.put_back())
    assert moving.record()["state"] == "putting_back"
    assert (moving.apps, moving.databases) == ([(OURS,)], {SHARED, OURS})
    moving.says("clear")
    assert moving.put_back().answer is Answer.PASSED
