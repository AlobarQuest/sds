"""Rule 9: an app is never without one application that serves it while it moves to the landlord's
build or back, and it can be taken back from wherever a move was left."""

import pytest

from sds.checks.result import Answer
from tests.landlord.move_build.conftest import OLD


@pytest.mark.parametrize("unhealthy", ["newapp1", OLD])
def test_rule_9_what_doesnt_turn_healthy_never_takes_over(moving, unhealthy):
    act = moving.move
    if unhealthy == OLD:
        act = moving.moved().put_back
    serves = moving.serving()
    moving.coolify.unhealthy.add(unhealthy)
    assert act().answer is not Answer.PASSED
    assert moving.serving() == serves
    assert moving.created()["uuid"] == serves[0]
    assert moving.gaps == []


def test_rule_9_the_app_is_served_at_every_moment_of_a_move_and_its_way_back(moving):
    for act in (moving.move, moving.put_back):
        assert act().answer is Answer.PASSED
    assert moving.gaps == []


@pytest.mark.parametrize("fails", [("POST", "deploy"), ("PATCH", "newapp1"), ("POST", "stop")])
def test_rule_9_a_move_that_failed_is_taken_back(moving, fails):
    moving.coolify.failing.add(fails)
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    assert moving.put_back().answer is Answer.PASSED
    assert moving.serving() == [OLD]
    assert moving.gaps == []
