"""What stands in front of the runner's parts: each act is refused unless this process holds the
record's lock, and each entry gets the time it's added."""

import threading
from datetime import timedelta

import pytest

from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Reply, get_permit_for
from sds.instance.acting import (
    Acting,
    EndingError,
    NotTheRunnerError,
    RunnersMemberRecord,
    RunnersModel,
    RunnersRecord,
    runners_sdk,
    runners_sender,
)
from sds.modules.model_station.contract import Conversation, Speaker, Turn
from sds.orchestrator.entries import ModelSendStarted, ModelSent, Moved
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.samples import MODEL, about_member
from tests.instance.conftest import INSTANCE

ORGANIZATION = "00000000-0000-4000-8000-000000000001"
ASKED = Conversation("made-up", (Turn(Speaker.SDS, "made-up"),))


class SettableLock:
    def __init__(self):
        self.is_held = True

    def held(self):
        return self.is_held


class Counts:
    """Takes any call by any name, and counts it."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *given, **named: self.calls.append(name)

    def __call__(self, *given) -> Reply:
        self.calls.append("sent")
        return Reply(200, b"")


@pytest.fixture
def lock():
    return SettableLock()


@pytest.fixture
def ending():
    return threading.Event()


@pytest.fixture
def acting(lock, ending):
    acting = Acting(lock)
    acting.begin(ending)
    return acting


def every_call(inner, acting):
    sdk = runners_sdk(lambda api, identity: inner, acting)("api", "identity")
    return [
        lambda: RunnersModel(inner, acting).send(ASKED),
        lambda: runners_sender(inner, acting)("GET", "url", {}, None, 1.0),
        lambda: sdk.login("token"),
        lambda: sdk.get("id"),
        lambda: sdk.update(ORGANIZATION, "id", "key", "value", "", []),
        lambda: sdk.list_secrets(ORGANIZATION),
        lambda: sdk.create(ORGANIZATION, "key", "value", "", []),
        lambda: sdk.delete(["id"]),
    ]


def test_each_call_goes_on_while_the_lock_is_held_and_none_once_its_lost(lock, ending, acting):
    inner = Counts()
    calls = every_call(inner, acting)
    for call in calls:
        call()
    assert len(inner.calls) == len(calls)

    lock.is_held = False
    for call in calls:
        with pytest.raises(NotTheRunnerError):
            call()
    assert len(inner.calls) == len(calls)
    assert ending.is_set()


def test_a_lock_found_lost_stays_lost(lock, acting):
    lock.is_held = False
    assert acting.may_act() is False
    lock.is_held = True
    assert acting.may_act() is False


def test_nothing_acts_before_the_lock_is_taken(lock):
    with pytest.raises(NotTheRunnerError):
        Acting(lock).check()


def test_the_outbound_guard_gives_a_refused_send_as_no_answer_and_sends_nothing(lock, acting):
    inner = Counts()
    lock.is_held = False
    guard = Outbound(runners_sender(inner, acting), sleep=lambda seconds: None)
    with pytest.raises(NoAnswer):
        guard.send(
            "GET",
            "host.example.test",
            "/path",
            query=(),
            headers={"User-Agent": "made-up"},
            permit=get_permit_for("host.example.test", "/path"),
            credential=None,
            body=None,
            timeout=1.0,
        )
    assert inner.calls == []


def test_each_entry_gets_the_time_its_added_and_none_is_added_once_the_lock_is_lost(
    record, member_record, clock, lock, acting
):
    works = RunnersRecord(record, acting, clock)
    members = RunnersMemberRecord(member_record, acting, clock)
    given = clock()
    member = MemberName(client="client-a", name="member-a")
    clock.later(90)

    works.add(Moved(work="work-a", stage=Stage.INTAKE, round=1, by=INSTANCE, at=given))
    members.add(about_member(member)[0])
    later = given + timedelta(seconds=90)
    assert [entry.at for entry in works.entries("work-a")] == [later]
    assert [entry.at for entry in members.entries(member)] == [later]

    lock.is_held = False
    with pytest.raises(NotTheRunnerError):
        works.add(Moved(work="work-b", stage=Stage.INTAKE, round=1, by=INSTANCE, at=given))
    with pytest.raises(NotTheRunnerError):
        members.add(about_member(member)[1])
    assert works.works() == ("work-a",)
    assert len(members.entries(member)) == 1


def test_a_runner_asked_to_end_settles_a_send_and_starts_no_other(record, clock, acting, ending):
    works = RunnersRecord(record, acting, clock)

    def started(number, most_cost):
        return ModelSendStarted(
            work="work-a",
            stage=Stage.MAKE,
            round=1,
            by=MODEL,
            at=clock(),
            call_name="write",
            number=number,
            most_cost=most_cost,
        )

    settled = ModelSent(
        work="work-a",
        stage=Stage.MAKE,
        round=1,
        by=MODEL,
        at=clock(),
        call_name="write",
        number=1,
        cost=2,
    )
    works.add(started(1, 9))
    ending.set()

    works.add(settled)
    with pytest.raises(EndingError):
        works.add(started(2, 7))
    assert [type(entry) for entry in record.kept] == [ModelSendStarted, ModelSent]
