"""Passes of the runner's loop, one after another with no wait, over the made-up instance of
`tests/instance/run/conftest.py`."""

import threading

import pytest

from sds.instance.runner import Runner
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Moved
from tests.instance.conftest import INSTANCE


class Passes:
    """`run(n)` runs `n` more passes of one runner. `restart` puts a new one in its place, which
    holds nothing in memory."""

    def __init__(self, wired, clock):
        self.clock = clock
        self.restart(wired)

    def restart(self, wired):
        self.left = 0
        self.runner = Runner(wired, self.clock, wait=self._wait)

    def _wait(self, seconds):
        self.left -= 1
        return self.left <= 0

    def run(self, passes=1):
        self.left = passes
        self.runner.run(threading.Event())


@pytest.fixture
def passes(clock):
    return lambda wired: Passes(wired, clock)


@pytest.fixture
def arrived(record, clock):
    """Work that arrived at a stage now, with nothing else in its record."""

    def arrive(work, stage):
        record.add(Moved(work=work, stage=stage, round=1, by=INSTANCE, at=clock()))

    return arrive


class StepsRaise:
    """The real orchestrator, but each step raises while `raising`, and otherwise gives `gives`."""

    def __init__(self, orchestrator, gives):
        self.record = orchestrator.record
        self.gives = gives
        self.raising = True

    def step(self, work, now):
        if self.raising:
            raise StageRaisedError("made-up")
        return self.gives


def titled(hub, title):
    return [alert for alert in hub.sent if alert["title"] == title and alert["status"] == "firing"]
