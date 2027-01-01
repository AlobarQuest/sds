"""Rule 35: the Warden's stop of the client, or one that can't be read, holds a move to the
landlord's build and its way back before they start and before each step that changes what runs or
serves. Cleared, they go on."""

import pytest

from sds.checks.result import Answer
from tests.landlord.move_build.conftest import OLD, Killed, moving_landlord

SET = ["stop\n", "clear \n", "", None]
# The changes that change what runs or serves.
ACTS = {"create", "start", "stop", "domains"}


def _is_held(result):
    assert result.answer is Answer.FAILED
    assert "the Warden's stop" in result.reason


@pytest.mark.parametrize("text", SET)
def test_rule_35_the_stop_holds_a_move_before_it_starts(moving, text):
    moving.says(text)
    moving.refused_by_the_stop()


@pytest.mark.parametrize("text", SET)
def test_rule_35_the_stop_holds_a_way_back_before_it_starts(moving, text):
    moving.moved()
    moving.says(text)
    before = moving.everything()
    _is_held(moving.put_back())
    assert (moving.everything(), moving.hand.did) == (before, [])


def test_rule_35_an_instance_that_isnt_running_counts_as_stopped(moving):
    moving.docker.containers_["client-a-instance"].started = False
    moving.refused_by_the_stop()


@pytest.mark.parametrize("way", ["there", "back"])
def test_rule_35_a_stop_set_after_any_change_lets_no_more_than_that_step_end(
    tmp_path, monkeypatch, way
):
    """The stop is set as each change is made, and the next one that changes what runs or serves
    isn't made."""
    held = 0
    for after in range(1, 30):
        with moving_landlord(tmp_path / f"{after}", monkeypatch) as moving:
            act = moving.move
            if way == "back":
                act = moving.moved().put_back
            moving.hand.killed_after = after
            try:
                act()
            except Killed:
                pass
            else:
                break
            moving.says("stop\n")
            done = len(moving.hand.did)
            result = act()
            more = [each[0] for each in moving.hand.did[done:]]
            if result.answer is Answer.PASSED:
                # Nothing that changes what serves was left but to take the old domains away.
                assert set(more) <= {"write", "domains", "record", "source", "no source"}
                continue
            held += 1
            _is_held(result)
            assert not ACTS & set(more)
            assert moving.serving()
            moving.says("clear")
            assert act().answer is Answer.PASSED
            assert moving.gaps == []
    assert held >= 6


def test_rule_35_the_stop_holds_the_build(moving):
    moving.coolify.failing.add(("PATCH", "bulk"))
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()
    moving.says("stop\n")
    _is_held(moving.move())
    assert moving.docker.builds == []
    assert moving.serving() == [OLD]
