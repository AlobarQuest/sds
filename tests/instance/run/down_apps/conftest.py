"""House rule 4's lane over a made-up app, run by the real runner, whose alerts go through its book
and the real sender to a made-up alert-hub that keeps which alerts are open."""

import json
import threading
from dataclasses import replace

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.instance.reporting import SaysWhereItLooked
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.wiring import wire
from sds.intake.restart_lane import RestartLane
from sds.modules.alert_hub.replies import WITHOUT_AN_ID
from tests.instance.conftest import ALERT_ID
from tests.instance.run.conftest import CREDENTIAL, unwrapped
from tests.members_and_directives.restart.conftest import NAME, RestartFlow


class KeepsAlerts:
    """alert-hub, as `sds.modules.alert_hub.sender` says it treats an alert: a firing one notifies
    unless it's open, and a resolved one that isn't open is ignored. While `unreachable`, it answers
    503. `took` holds the status of each alert it took about an app that's down."""

    def __init__(self):
        self.unreachable = False
        self.open = set()
        self.notified = []
        self.took = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        if self.unreachable:
            return Reply(503, b"")
        alert = json.loads(body)
        if alert["title"] == RunnerAlert.APP_DOWN.title:
            self.took.append(alert["status"])
        outcome = self._outcome(alert)
        alert_id = None if outcome == WITHOUT_AN_ID else ALERT_ID
        reply = {"status": "accepted", "id": alert_id, "outcome": outcome}
        return Reply(202, json.dumps(reply).encode())

    def _outcome(self, alert):
        key = alert["key"]
        if alert["status"] == "resolved":
            if key not in self.open:
                return WITHOUT_AN_ID
            self.open.remove(key)
            return "resolved"
        if key in self.open:
            return "repeat"
        self.open.add(key)
        self.notified.append(alert)
        return "created"

    def outages(self):
        return [each for each in self.notified if each["title"] == RunnerAlert.APP_DOWN.title]


class DownApp:
    """One member's app, and an instance that looks at it. `off` turns house rule 4 off. The lane
    and the runner ask the same `stop`."""

    def __init__(self, wired_again, clock, hub, stop):
        self.flow = RestartFlow()
        self.flow.stop = stop
        self.app = self.flow.app
        self.hub = hub
        self.off = False
        self._wired_again = wired_again
        self._clock = clock
        self.start()

    def start(self):
        """A new instance over the same record, holding nothing in memory. Its lane is held as the
        wiring holds house rule 4's."""
        off = frozenset({NAME.name}) if self.off else frozenset()
        lane = SaysWhereItLooked(self.flow.a_lane(off=off))
        wired = self._wired_again()
        [joined] = [each for each in wired.reporters if type(unwrapped(each)) is RestartLane]
        wired = replace(wired, reporters=(replace(joined, reporter=lane),))
        self._runner = Runner(wired, self._clock, wait=lambda seconds: True)

    def look(self, *answers, up=False):
        """One run of the lane, and the runner's pass around it, once the lane is due again."""
        self.app.up = up
        self.app.answers = list(answers)
        self._clock.later(300)
        self.flow.now = self._clock()
        self._runner.run(threading.Event())

    def restarts_it(self):
        """The restart the lane started goes through every stage, and brings the app back."""
        [self.flow.work] = self.flow.works()
        self.flow.run()
        assert self.app.up


@pytest.fixture
def hub():
    return KeepsAlerts()


@pytest.fixture
def down_app(settings, outside, clock, hub, stop):
    def wired_again():
        return wire(settings, outside, clock=clock, credential=CREDENTIAL)

    return DownApp(wired_again, clock, hub, stop)
