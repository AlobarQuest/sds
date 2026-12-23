"""The heartbeat of a process that waits for the record's lock: it's ready and says it waits, and it
never says all is well, since the runner that acts is another's. An alert of its own that didn't
arrive is a failure."""

import threading
from dataclasses import replace

from sqlalchemy.exc import OperationalError

from sds.checks.result import Answer
from sds.instance.runner_health import RunnerState
from tests.instance.run.heartbeat.conftest import LIMITS
from tests.instance.run.one_runner.test_rule_21 import Answers, PassesTime, waiting


def test_a_wait_is_ready_and_says_so_and_sends_no_heartbeat(on_ticks, clock, sender, ticks, beat):
    wired = on_ticks()
    waiting(wired, clock, sender, Answers(False), poll=1.0).run(PassesTime(2))

    look = wired.health.look()
    assert (look.runner, look.ready.answer) == (RunnerState.WAITS, Answer.PASSED)
    assert beat(wired) is None

    # It asks no more, so it doesn't only wait.
    ticks.later(LIMITS.a_pass + 1)
    assert wired.health.look().ready.answer is Answer.FAILED


def test_an_alert_the_wait_couldnt_send_reaches_health_and_the_heartbeat(
    on_ticks, clock, sender, hub, beat
):
    wired = on_ticks()
    hub.raises = OSError("made-up")
    lock = Answers(OperationalError("made-up", None, Exception("made-up")))
    waiting(wired, clock, sender, lock, poll=1.0).run(PassesTime(2))

    assert wired.health.alerts().answer is Answer.FAILED
    assert beat(wired) == "failure"


def test_once_the_lock_is_held_the_waits_failed_alert_counts_no_more(
    on_ticks, clock, sender, hub, beat
):
    """The pass's own check of the path says whether alerts arrive now."""
    ending = threading.Event()

    class EndsTheRunner:
        def report(self, now):
            ending.set()
            return ()

    class Lock(Answers):
        def take(self):
            taken = super().take()
            hub.raises = None
            return taken

        def release(self):
            pass

    wired = on_ticks(EndsTheRunner())
    hub.raises = OSError("made-up")
    lock = Lock(OperationalError("made-up", None, Exception("made-up")), True)
    one = waiting(replace(wired, every=0), clock, sender, lock, poll=0.0)
    # The made-up record's address is never opened.
    one._connected = lambda: None
    one.run(ending)

    assert wired.health.look().runner is RunnerState.IN_TIME
    assert beat(wired) == "success"
