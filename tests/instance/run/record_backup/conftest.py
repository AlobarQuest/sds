"""The lane that has the instance's own record backed up, over a record in memory and a made-up
landlord's backup caller; and the runner with that lane alone, in the instance's real wiring. The
tests' clock starts at noon, ten hours past the night's time. Nothing here is real."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from sds.instance.record_backup_lane import RecordBackupLane
from sds.instance.runner import Runner
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.record_backups import RecordBackedUp
from tests.instance.run.conftest import unwrapped

CLIENT = "client-a"
INSTANCE = Actor(ActorKind.INSTANCE, "instance-made-up")
AT = 120
GRACE = timedelta(hours=2)
NIGHT = datetime(2026, 12, 15, 2, tzinfo=UTC)
A_DAY = timedelta(days=1)
AN_HOUR = 60 * 60


@pytest.fixture
def a_lane(record, backups, stop, clock):
    """Builds the lane as a start does, with nothing in memory."""

    def build(**changes):
        lane = RecordBackupLane(
            client=CLIENT,
            by=INSTANCE,
            record=record,
            back_up=backups.back_up,
            stop=stop,
            at=AT,
            grace=GRACE,
            clock=clock,
        )
        return replace(lane, **changes)

    return build


@pytest.fixture
def nights(record):
    """The nights the record holds a good backup for."""
    return lambda: [entry.night for entry in record.kept if type(entry) is RecordBackedUp]


@pytest.fixture
def alone(wired):
    """The wired instance with the record's backup lane alone. An alert still open is never sent
    again, so one sent again was closed."""
    [lane] = [each for each in wired.reporters if type(unwrapped(each)) is RecordBackupLane]
    wired.sender.every = timedelta(days=365)
    return replace(wired, reporters=(lane,))


@pytest.fixture
def own_lane(alone):
    """The lane inside `alone`, whose `back_up` a test may change."""
    lane = unwrapped(alone.reporters[0])
    assert isinstance(lane, RecordBackupLane)
    return lane


@pytest.fixture
def a_pass(alone, clock):
    """One pass of one runner, and what its loop does with the alerts after it."""
    runner = Runner(alone, clock)

    def run():
        runner.one_pass()
        alone.sender.end_of_pass()

    return run


@pytest.fixture
def titles(hub):
    """How many times an alert was sent, firing unless `status` says resolved."""

    def times(alert, status="firing"):
        return [(sent["title"], sent["status"]) for sent in hub.sent].count((alert.title, status))

    return times
