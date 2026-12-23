"""Rule 21, for a runner that can't raise its own alert: a pass that hangs, or a lane that stops
finishing, is seen from outside the runner, and so is an alert that didn't arrive. A heartbeat that
isn't sent is sent again at the next beat."""

import threading
from contextlib import contextmanager

import pytest
from structlog.testing import capture_logs

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import ATTEMPTS
from sds.instance.off_the_loop import NotConnectedYetError
from sds.instance.runner import Runner
from sds.instance.runner_health import LaneState, RunnerHealth, RunnerState
from sds.orchestrator.stop import Switch
from tests.instance.run.conftest import START
from tests.instance.run.heartbeat.conftest import LANE, LIMITS

LONGEST = 10


def a_pass(wired, clock, **given):
    """One pass of the runner's loop."""
    Runner(wired, clock, wait=lambda seconds: True, **given).run(threading.Event())


@contextmanager
def hung(run):
    """`run`, given a gate it waits at, on a thread that's still in it inside the `with`."""
    entered, gate = threading.Event(), threading.Event()

    def wait():
        entered.set()
        assert gate.wait(LONGEST)

    thread = threading.Thread(target=run, args=(wait,), daemon=True)
    thread.start()
    try:
        assert entered.wait(LONGEST)
        yield
    finally:
        gate.set()
        thread.join(LONGEST)


def test_rule_21_a_hung_pass_fails_health_and_ends_the_success_beats(on_ticks, clock, ticks, beat):
    wired = on_ticks()
    assert wired.health.look().ready.answer is Answer.COULDNT_CHECK
    assert beat(wired) is None

    a_pass(wired, clock)
    assert wired.health.look().ready.answer is Answer.PASSED
    assert beat(wired) == "success"

    with hung(lambda wait: a_pass(wired, clock, connected=wait)):
        ticks.later(LIMITS.a_pass)
        assert beat(wired) == "success"
        ticks.later(1)
        assert wired.health.look().ready.answer is Answer.FAILED
        assert beat(wired) == "failure"
    assert beat(wired) == "success"


def test_rule_21_a_first_pass_that_hangs_fails_once_its_time_is_up(on_ticks, clock, ticks):
    wired = on_ticks()
    with hung(lambda wait: a_pass(wired, clock, connected=wait)):
        assert wired.health.look().ready.answer is Answer.COULDNT_CHECK
        ticks.later(LIMITS.a_pass + 1)
        assert wired.health.look().runner is RunnerState.LATE


def test_rule_21_passes_that_only_raise_dont_count_as_finished(on_ticks, clock, ticks):
    def raises():
        raise OSError("made-up")

    wired = on_ticks()
    for _ in range(3):
        a_pass(wired, clock, connected=raises)
        ticks.later(LIMITS.a_pass / 2)
    assert wired.health.look().runner is RunnerState.LATE


class Gated:
    """A lane whose run waits at `gate` while `hangs`, then raises `raises`, if anything."""

    def __init__(self):
        self.gate, self.entered = threading.Event(), threading.Event()
        self.hangs = False
        self.raises: Exception | None = None

    def report(self, now):
        if self.hangs:
            self.entered.set()
            assert self.gate.wait(LONGEST)
        if self.raises is not None:
            raise self.raises
        return ()


def test_rule_21_a_lane_that_stopped_finishing_is_a_failure_that_names_it(
    on_ticks, clock, ticks, beat
):
    lane = Gated()
    wired = on_ticks(lane)
    a_pass(wired, clock)
    assert beat(wired) == "success"

    lane.hangs = True
    try:
        a_pass(wired, clock)
        assert lane.entered.wait(LONGEST)
        assert beat(wired) == "success"
        ticks.later(LIMITS.a_lane + 1)
        # Passes still finish: only the lane is late.
        a_pass(wired, clock)
        assert wired.health.look().ready.answer is Answer.PASSED
        assert wired.health.look().lanes == {LANE: LaneState.LATE}
        with capture_logs() as logs:
            assert beat(wired) == "failure"
        assert LANE in logs[0]["reason"] and "late" in logs[0]["reason"]
    finally:
        lane.gate.set()


def test_rule_21_a_lane_whose_last_run_raised_is_a_failure_until_one_finishes(
    on_ticks, clock, beat
):
    lane = Gated()
    lane.raises = OSError("made-up")
    wired = on_ticks(lane)
    a_pass(wired, clock)
    assert beat(wired) == "failure"

    lane.raises = None
    a_pass(wired, clock)
    assert beat(wired) == "success"


def test_rule_21_a_lane_that_never_gets_its_connection_is_late_after_its_limit(
    on_ticks, clock, ticks, beat
):
    lane = Gated()
    wired = on_ticks(lane)
    a_pass(wired, clock)
    lane.raises = NotConnectedYetError()
    a_pass(wired, clock)
    ticks.later(LIMITS.a_lane)
    a_pass(wired, clock)
    assert beat(wired) == "success"

    ticks.later(1)
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.LATE}
    assert beat(wired) == "failure"

    lane.raises = None
    a_pass(wired, clock)
    assert beat(wired) == "success"


def test_rule_21_the_time_the_stop_held_a_lane_isnt_time_it_waited_for_a_connection(
    on_ticks, clock, ticks, stop
):
    lane = Gated()
    wired = on_ticks(lane)
    a_pass(wired, clock)
    lane.raises = NotConnectedYetError()
    a_pass(wired, clock)
    stop.switch = Switch.STOPPED
    a_pass(wired, clock)
    ticks.later(LIMITS.a_lane + 1)
    stop.switch = Switch.CLEAR
    a_pass(wired, clock)
    assert wired.health.look().lanes == {LANE: LaneState.IN_TIME}


def test_rule_21_a_lane_with_a_limit_of_its_own_is_late_by_that_one(ticks):
    health = RunnerHealth(LIMITS, lambda: Result("made up", Answer.PASSED), ticks)

    class Slow:
        def report(self, now):
            ticks.later(LIMITS.a_lane + 1)
            return ()

    own = health.timed("its own", Slow(), LIMITS.a_lane * 2)
    lanes = health.timed("the lanes'", Slow())
    for lane in (own, lanes):
        lane.report(START)
    assert health.look().lanes == {"its own": LaneState.IN_TIME, "the lanes'": LaneState.LATE}


def test_rule_21_an_alert_that_didnt_arrive_is_a_failure_until_one_does(on_ticks, clock, hub, beat):
    wired = on_ticks()
    hub.raises = OSError("made-up")
    a_pass(wired, clock)
    assert beat(wired) == "failure"

    hub.raises = None
    a_pass(wired, clock)
    assert beat(wired) == "success"


def test_rule_21_an_alert_path_nothing_checks_ends_the_beats_once_its_time_is_up(
    on_ticks, clock, ticks, beat, monkeypatch
):
    wired = on_ticks()
    monkeypatch.setattr(wired.sender, "end_of_pass", lambda: None)
    a_pass(wired, clock)
    ticks.later(LIMITS.alerts)
    assert beat(wired) == "success"
    # The health answer says what's so all the same.
    assert wired.health.look().alerts.answer is Answer.COULDNT_CHECK
    ticks.later(1)
    assert beat(wired) is None


def test_rule_21_a_send_that_fails_is_logged_and_the_next_beat_sends_again(
    heartbeat, healthchecks, address
):
    healthchecks.replies = [OSError("no route")] * ATTEMPTS
    passed = Result("made up", Answer.PASSED)
    with capture_logs() as logs:
        heartbeat.beat(passed)
        heartbeat.beat(passed)
    assert [log["event"] for log in logs] == ["the heartbeat wasn't sent"]
    assert healthchecks.sent == [address] * (ATTEMPTS + 1)


def test_rule_21_an_error_in_one_beat_doesnt_end_the_schedule_and_the_end_does(
    beats, healthchecks, address
):
    ending, sent = threading.Event(), threading.Event()
    asked = []

    def health():
        asked.append(None)
        if len(asked) == 1:
            raise RuntimeError("zz-made-up")
        if len(asked) > 2:
            sent.set()
        return Result("made up", Answer.PASSED)

    with capture_logs() as logs:
        beating = threading.Thread(target=beats(health).run, args=(ending,))
        beating.start()
        try:
            assert sent.wait(LONGEST)
        finally:
            ending.set()
            beating.join(LONGEST)
    assert not beating.is_alive()
    assert set(healthchecks.sent) == {address}
    assert [log["error"] for log in logs] == ["RuntimeError"]


@pytest.mark.parametrize("state", [RunnerState.FIRST, RunnerState.LATE])
def test_rule_21_a_runner_that_isnt_ready_says_why(on_ticks, ticks, state):
    wired = on_ticks()
    if state is RunnerState.LATE:
        ticks.later(LIMITS.a_pass + 1)
    assert wired.health.look().ready.reason == state.value
