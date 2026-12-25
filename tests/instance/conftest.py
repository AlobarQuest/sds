import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Alarm, Condition
from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings
from sds.modules.alert_hub.alert import raised_again
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import Orchestrator
from sds.orchestrator.entries import Moved, Outcome, StageLine, Stopped
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import LAST, Stage
from sds.orchestrator.stations import Stations


@pytest.fixture
def configuration_file(tmp_path):
    return tmp_path / "configuration.toml"


@pytest.fixture
def read(configuration_file):
    """Read this text as the configuration file, for these declarations."""

    def read_text(text, *declared):
        configuration_file.write_bytes(text if isinstance(text, bytes) else text.encode())
        return read_settings(configuration_file, Declarations(declared))

    return read_text


@pytest.fixture
def refused(read):
    """The problems that this text is refused for."""

    def problems(text, *declared):
        with pytest.raises(SettingsRefusedError) as refusal:
            read(text, *declared)
        return refusal.value.problems

    return problems


# The work alarm's parts: a real orchestrator over a small record, and a real alert sender over
# the outbound guard with a made-up alert-hub in place of the HTTPS sender. Nothing here is real,
# and no test reaches alert-hub.

START = datetime(2026, 1, 1, tzinfo=UTC)
LIMIT = timedelta(hours=1)
# How long a held change waits before it's raised again, in seconds, as the setting gives it.
HELD_EVERY = 6 * 60 * 60
INSTANCE = Actor(ActorKind.INSTANCE, "instance-a")
HOST = "alerts.example.test"
MADE_UP_TOKEN = "made-up-alert-hub-token-for-tests"
ALERT_ID = "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"


class SmallRecord:
    """Gives back the entries a test adds. An exception in `raises` is raised in place of any."""

    def __init__(self):
        self.kept = []
        self.raises = None

    def entries(self, work):
        if self.raises is not None:
            raise self.raises
        return tuple(entry for entry in self.kept if entry.work == work)

    def add(self, entry):
        self.kept.append(entry)

    def arrived(self, work, stage=Stage.MAKE, at=START):
        self.add(Moved(work=work, stage=stage, round=1, by=INSTANCE, at=at))

    def stopped(self, work, reason, stage=Stage.MAKE, at=START):
        self.arrived(work, stage, at)
        self.add(Stopped(work=work, stage=stage, round=1, by=INSTANCE, at=at, reason=reason))

    def finished(self, work, at=START):
        self.arrived(work, LAST, at)
        self.add(
            StageLine(
                work=work,
                stage=LAST,
                round=1,
                by=INSTANCE,
                at=at,
                outcome=Outcome.DONE,
                line="watched, and all was well",
            )
        )


class NeverAsked:
    """Stands for the Warden's stop and the stations: the alarm reads the record and asks
    nothing."""

    def ask(self, stage):
        raise AssertionError("the alarm asked the Warden's stop")

    def call(self, asked):
        raise AssertionError("the alarm called a station")


@dataclass
class MadeUpAlertHub:
    """Stands where the HTTPS sender stands. Takes every alert, or gives `reply` when a test sets
    one; an exception in `raises` is raised in place of either."""

    reply: Reply | None = None
    raises: Exception | None = None
    sent: list[dict] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        alert = json.loads(body)
        self.sent.append(alert)
        if self.raises is not None:
            raise self.raises
        if self.reply is not None:
            return self.reply
        outcome = "resolved" if alert["status"] == "resolved" else "created"
        taken = {"status": "accepted", "id": ALERT_ID, "outcome": outcome}
        return Reply(202, json.dumps(taken).encode())


class Setup:
    """The caller's part: a key from the work, the condition, and a held change's count, and a
    severity from the work and the condition."""

    def key(self, work, condition, count):
        return raised_again(f"sds:work:{work}:{condition.name.lower()}", count)

    def severity(self, work, condition):
        return "critical" if condition is Condition.STOPPED else "warning"


@pytest.fixture
def record():
    return SmallRecord()


@pytest.fixture
def hub():
    return MadeUpAlertHub()


@pytest.fixture
def orchestrator(record):
    never = NeverAsked()
    return Orchestrator(
        instance=INSTANCE,
        record=record,
        stages={},
        stations=Stations(person=never, model=None, modules={}),
        stop=never,
        budget=Budget(attempts=1, cost=0),
        limits=TimeLimits({stage: LIMIT for stage in Stage}),
        size_limit=3,
        wait=0,
    )


@pytest.fixture
def sender(hub):
    outbound = Outbound(hub, sleep=lambda seconds: None)
    return AlertSender(HOST, SecretValue(MADE_UP_TOKEN), outbound, timeout=5.0)


@pytest.fixture
def setup():
    return Setup()


@pytest.fixture
def alarm(orchestrator, sender, setup):
    return Alarm(orchestrator, sender, setup, HELD_EVERY)


@pytest.fixture
def start():
    """When the record's made-up work arrives, unless a test says otherwise."""
    return START


@pytest.fixture
def limit():
    """The time limit at every stage."""
    return LIMIT


@pytest.fixture
def late():
    """A time past the limit of work that arrived at `START`."""
    return START + LIMIT + timedelta(minutes=1)
