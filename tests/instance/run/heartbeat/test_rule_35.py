"""Rule 35, for the heartbeat: a stop the Warden set isn't a failure, so the success goes on under
it; one that can't be read couldn't check, so nothing is sent."""

import threading

import pytest

from sds.checks.result import Answer
from sds.instance.runner import Runner
from sds.instance.runner_health import LaneState
from sds.orchestrator.stop import Switch
from tests.instance.run.heartbeat.conftest import LANE


def a_pass(wired, clock):
    Runner(wired, clock, wait=lambda seconds: True).run(threading.Event())


class Raises:
    def report(self, now):
        raise OSError("made-up")


@pytest.mark.parametrize("lane", [None, Raises()], ids=["never ran", "raised before"])
def test_rule_35_a_stop_set_on_purpose_isnt_a_failure(on_ticks, clock, stop, beat, lane):
    wired = on_ticks(lane)
    if lane is not None:
        a_pass(wired, clock)
        assert beat(wired) == "failure"
    stop.switch = Switch.STOPPED
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.HELD}
    assert beat(wired) == "success"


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
