"""Rule 11: only a hold by the instance and a lift by the Warden count. The record refuses any
other, so the read relies on the record's own entries and checks no actor itself."""

import json

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Held, Lifted
from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.samples import NOON, REVERT
from tests.orchestrator.held_updates.conftest import (
    MEMBER,
    a_work,
    add_all,
    held,
    proposed,
    requested,
)

AT_WATCH = {"stage": Stage.WATCH_AND_REPORT, "round": 1, "at": NOON}


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.INSTANCE])
def test_rule_11_a_hold_by_anyone_but_the_instance_isnt_an_entry(kind):
    with pytest.raises(ValueError):
        Held(work="work-a", **AT_WATCH, by=Actor(kind, "someone"), commit=REVERT)


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind is not ActorKind.WARDEN])
def test_rule_11_a_lift_by_anyone_but_the_warden_isnt_an_entry(kind):
    with pytest.raises(ValueError):
        Lifted(work="work-a", **AT_WATCH, by=Actor(kind, "someone"))


def _put(postgres, insert, work, kind, by_kind, body="{}"):
    """Puts a row in without the record's path, as no operational function can."""
    with postgres.database.engine("owner").begin() as connection:
        stage = Stage.WATCH_AND_REPORT.value
        insert(connection, work, kind=kind, stage=stage, by_kind=by_kind, body=body)


def test_rule_11_a_stored_hold_by_another_makes_the_read_raise(postgres, insert):
    work = a_work()
    add_all(postgres, requested(work), proposed(work))
    body = json.dumps({"commit": REVERT})
    _put(postgres, insert, work, "Held", ActorKind.WARDEN.value, body)
    with pytest.raises(UnreadableEntryError):
        HeldUpdatesOnTheRecord(postgres).held_updates(MEMBER)


def test_rule_11_a_stored_lift_by_another_makes_the_read_raise(postgres, insert):
    work = a_work()
    add_all(postgres, requested(work), proposed(work), held(work))
    _put(postgres, insert, work, "Lifted", ActorKind.INSTANCE.value)
    with pytest.raises(UnreadableEntryError):
        HeldUpdatesOnTheRecord(postgres).held_updates(MEMBER)
