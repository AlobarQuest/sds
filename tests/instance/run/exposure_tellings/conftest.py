"""A wired instance whose record holds one exposed credential SDS can't rotate, run by whole passes
of its runner on the test's clock."""

import pytest

from sds.instance.runner_alerts import RunnerAlert
from sds.instance.wiring import wire
from tests.instance.run.alerts.conftest import Passes, titled
from tests.instance.run.conftest import CREDENTIAL
from tests.instance.run.test_exposure_alerts import exposed

A_DAY = 24 * 60 * 60


class Told:
    """`keys` are those of the alerts sent for the exposure's tellings, in order, each try
    included."""

    def __init__(self, settings, outside, clock, hub):
        self._parts = (settings, outside)
        self._clock = clock
        self._hub = hub
        self.start()

    def start(self):
        """A new process on the same record, which holds nothing in memory."""
        settings, outside = self._parts
        self.wired = wire(settings, outside, clock=self._clock, credential=CREDENTIAL)
        self._passes = Passes(self.wired, self._clock)

    def run(self, passes=1):
        self._passes.run(passes)

    def a_day_later(self):
        self._clock.later(A_DAY)
        self.run()

    @property
    def keys(self):
        return [alert["key"] for alert in titled(self._hub, RunnerAlert.EXPOSED_CREDENTIAL.title)]


@pytest.fixture
def expose(settings, outside, clock, record, hub):
    def start(secret="made_up_secret"):
        exposed(record, clock, secret)
        return Told(settings, outside, clock, hub)

    return start
