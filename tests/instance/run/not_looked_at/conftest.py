"""One lane over its own made-up member, run by the real runner, whose alerts go through its book to
a made-up alert-hub."""

from dataclasses import replace

import pytest

from sds.instance.reporting import SaysWhereItLooked
from tests.instance.run.alerts.conftest import passes
from tests.instance.run.conftest import named

__all__ = ["passes"]


class Looked:
    """`look` is one run of the flow's lane, `later` after the last, and the runner's pass around
    it. `statuses` are those sent on a key."""

    def __init__(self, wired, passes, clock, hub, flow):
        self.instance = wired.instance
        self._flow, self._clock, self._hub = flow, clock, hub
        self._loop = passes(replace(wired, reporters=named(SaysWhereItLooked(flow.lane))))

    def look(self, **later):
        self._flow.later(**later)
        self._clock.now = self._flow.now
        self._loop.run()

    def statuses(self, key):
        return [each["status"] for each in self._hub.sent if each["key"] == key]


@pytest.fixture
def looked(wired, passes, clock, hub):
    return lambda flow: Looked(wired, passes, clock, hub, flow)
