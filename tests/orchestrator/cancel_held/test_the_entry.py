"""The client's `Cancelled` and the record's check of it (HQ decision D-156): a cancel at Watch and
report is built, and the record takes it only for held work, in the round of its `Held`, before
the Warden's lift there. A cancel at Release is never built."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Cancelled, Held, Lifted, Moved
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedCancelledError
from tests.orchestrator.conftest import InMemoryRecord

WORK = "work-1"
AT = datetime(2026, 12, 12, 12, tzinfo=UTC)
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
WATCH = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "at": AT}


def cancel(round=1, stage=Stage.WATCH_AND_REPORT):
    return Cancelled(work=WORK, stage=stage, round=round, by=CLIENT, at=AT)


def record_of(*entries):
    record = InMemoryRecord()
    for entry in (Moved(**WATCH, round=1, by=INSTANCE), *entries):
        record.add(entry)
    return record


def held(round=1):
    return Held(**WATCH, round=round, by=INSTANCE, commit="3" * 40)


def test_a_cancel_at_watch_and_report_is_built():
    assert cancel().stage is Stage.WATCH_AND_REPORT


def test_a_cancel_at_release_isnt_built():
    with pytest.raises(ValueError):
        cancel(stage=Stage.RELEASE)


def test_the_record_takes_a_cancel_of_held_work_in_its_held_round():
    record = record_of(held())
    record.add(cancel())
    assert record.entries(WORK)[-1] == cancel()


@pytest.mark.parametrize(
    "kept",
    [(), (held(2),), (held(), Lifted(**WATCH, round=1, by=WARDEN))],
    ids=["not held", "held in another round", "held and lifted"],
)
def test_the_record_refuses_a_cancel_at_watch_and_report_otherwise(kept):
    record = record_of(*kept)
    before = record.entries(WORK)
    with pytest.raises(RefusedCancelledError):
        record.add(cancel())
    assert record.entries(WORK) == before
