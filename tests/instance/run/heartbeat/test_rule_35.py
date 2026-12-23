"""Rule 35, for the heartbeat: a stop the Warden set isn't a failure, so the success goes on under
it; one that can't be read couldn't check, so nothing is sent."""

import threading

import pytest

from sds.checks.result import Answer
from sds.instance.runner import Runner
from sds.instance.runner_health import LaneState
from sds.orchestrator.stop import Switch
from tests.instance.run.heartbeat.conftest import LANE, LIMITS


def a_pass(wired, clock):
    Runner(wired, clock, wait=lambda seconds: True).run(threading.Event())


class Raises:
    def report(self, now):
        raise OSError("made-up")


@pytest.mark.parametrize("ran", [False, True], ids=["never ran", "ran well before"])
def test_rule_35_a_stop_set_on_purpose_isnt_a_failure(on_ticks, clock, stop, beat, ran):
    wired = on_ticks()
    if ran:
        a_pass(wired, clock)
    stop.switch = Switch.STOPPED
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.HELD}
    assert beat(wired) == "success"


def test_rule_35_a_lane_that_had_failed_still_shows_so_under_the_stop(on_ticks, clock, stop, beat):
    wired = on_ticks(Raises())
    a_pass(wired, clock)
    stop.switch = Switch.STOPPED
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.RAISED}
    assert beat(wired) == "failure"


def test_rule_35_a_lane_that_was_late_still_shows_so_under_the_stop(
    on_ticks, clock, ticks, stop, beat
):
    class Slow:
        def report(self, now):
            ticks.later(LIMITS.a_lane + 1)
            return ()

    wired = on_ticks(Slow())
    a_pass(wired, clock)
    stop.switch = Switch.STOPPED
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.LATE}
    assert beat(wired) == "failure"


def test_rule_35_a_stop_that_cant_be_read_sends_nothing_and_the_instance_is_still_ready(
    on_ticks, clock, stop, beat
):
    wired = on_ticks()
    a_pass(wired, clock)
    stop.switch = Switch.UNREADABLE
    a_pass(wired, clock)
    assert beat(wired) is None
    assert wired.health.look().ready.answer is Answer.PASSED

    stop.switch = Switch.CLEAR
    a_pass(wired, clock)
    assert beat(wired) == "success"
