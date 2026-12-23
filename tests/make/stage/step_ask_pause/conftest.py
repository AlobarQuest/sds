"""Make's asks of a step still running, each later one waiting its pause, on the conveyor. `STEPS`
says, for the install and for the round's write, how many of Make's calls come before it, and which
of `Making`'s scripts holds its answers."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.step_ask_pause import is_a_later_ask_of_a_step
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.paused_reads import PausedReads
from tests.make.stage.conftest import INSTALL, RUN_ANSWERS, WRITE, WRITE_ANSWERS

PAUSE = 30
STEPS = {
    INSTALL: (3, "runs", RUN_ANSWERS["running"]),
    WRITE: (5, "writes", WRITE_ANSWERS["running"]),
}


class RunningFor(dict):
    """A script that answers running until `seconds` after the first ask that reached the module,
    and then as `Making` does by itself. `reached` holds each ask that did: its name, and when."""

    def __init__(self, flow, running, seconds):
        super().__init__()
        self.flow = flow
        self.running = running
        self.seconds = seconds
        self.reached = []

    def get(self, name, default=None):
        self.reached.append((name, self.flow.now))
        since = self.flow.now - self.reached[0][1]
        return self.running if since.total_seconds() < self.seconds else default


def pause_the_asks(flow, stations):
    """Put a pause that remembers nothing in front of `stations`, as a start does."""
    for module, station in stations.items():
        flow.modules[module] = PausedReads(
            station, pause=PAUSE, clock=lambda: flow.now, pausing=is_a_later_ask_of_a_step
        )


@pytest.fixture
def paused(making):
    """Builds the work just before its call named `name`, whose step runs for `seconds`. Gives back
    its flow, its script, and what a restart does to the pauses."""

    def build(name, seconds):
        before, script, running = STEPS[name]
        flow = making.to_make()
        steps = RunningFor(flow, running, seconds)
        setattr(making, script, steps)
        stations = {module: flow.modules[module] for module in (SECRET_STORE, GITHUB)}
        pause_the_asks(flow, stations)
        making.asked_and_replied(before)
        return flow, steps, lambda: pause_the_asks(flow, stations)

    return build
