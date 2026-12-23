"""The runner's health on a clock the tests move, a heartbeat over the made-up Healthchecks, and its
address, made when the tests run and placed as a person places it."""

import json
import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.instance.heartbeat import Beats, instances_heartbeat
from sds.instance.off_the_loop import Background, ReporterOffTheLoop
from sds.instance.reporting import NamedLane
from sds.instance.runner_health import Limits, RunnerHealth
from sds.modules.alert_hub.replies import WITHOUT_AN_ID
from tests.instance.conftest import MadeUpAlertHub

LIMITS = Limits(a_pass=100, a_lane=50, alerts=30)
LANE = "a made-up lane"


class Ticks:
    """A clock that only goes forward, in seconds, and only when a test says."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def later(self, seconds):
        self.now += seconds


class Healthchecks:
    """Stands where the HTTPS sender stands: keeps each address it's sent to, and gives each of
    `replies` in turn, raising one that's an error, then its own `OK`."""

    def __init__(self):
        self.sent = []
        self.replies = []

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append(url)
        reply = self.replies.pop(0) if self.replies else Reply(200, b"OK")
        if isinstance(reply, Exception):
            raise reply
        return reply


class AnswersEachStatus(MadeUpAlertHub):
    """alert-hub as it answers each status, so the path's own check can pass too."""

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        reply = super().__call__(method, url, headers, body, timeout, largest_body)
        if json.loads(body)["status"] == "firing":
            return reply
        ignored = {"status": "accepted", "id": None, "outcome": WITHOUT_AN_ID}
        return Reply(202, json.dumps(ignored).encode())


class Quiet:
    """A lane that reports nothing."""

    def report(self, now):
        return ()


@pytest.fixture
def hub():
    return AnswersEachStatus()


@pytest.fixture
def ticks():
    return Ticks()


@pytest.fixture
def healthchecks():
    return Healthchecks()


@pytest.fixture
def address():
    return f"https://healthchecks.example.test/ping/{secrets.token_hex(16)}"


@pytest.fixture
def placed(tmp_path, address):
    path = tmp_path / "heartbeat-address"
    path.write_text(address)
    path.chmod(0o400)
    return path


@pytest.fixture
def heartbeat(placed, healthchecks):
    return instances_heartbeat(
        PlacedFile(placed), Outbound(healthchecks, sleep=lambda seconds: None)
    )


@pytest.fixture
def on_ticks(wired, ticks):
    """The wired instance with its runner's health on `ticks`, and with `lane` its one lane, run off
    the loop."""

    def build(lane=None, *, only_alerts=False):
        health = RunnerHealth(LIMITS, wired.sender.path, ticks)
        timed = health.timed(LANE, lane or Quiet())
        off = ReporterOffTheLoop(timed, Background(grace=0.2))
        return replace(wired, health=health, reporters=(NamedLane(LANE, off, only_alerts),))

    return build


@pytest.fixture
def beat(heartbeat, healthchecks, address):
    """Sends one beat for a wired instance, and gives what was sent: `success`, `failure`, or
    None."""

    def one(wired):
        before = len(healthchecks.sent)
        heartbeat.beat(wired.health.look().whole)
        said = {address: "success", f"{address}/fail": "failure"}
        sent = [said[url] for url in healthchecks.sent[before:]]
        assert len(sent) <= 1
        return sent[0] if sent else None

    return one


@pytest.fixture
def beats(heartbeat):
    return lambda health, every=0.01: Beats(heartbeat, health, every)
