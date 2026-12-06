"""The read gives the works as the caller's own frozen values: each work's name, member, entries,
place, and versions, and each unread work by name and why."""

import dataclasses
from types import MappingProxyType

import pytest

from sds.change_manager.caller import Place, UnreadWork, Work
from sds.instance.web import wire
from sds.intake.answers import Taken
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.change_manager.conftest import WORK

PLACE = {
    wire.STAGE: "Decide",
    wire.ROUND: 1,
    wire.FINISHED: False,
    wire.STOPPED: False,
    wire.CANCELLED: False,
    wire.CLOSED: False,
    wire.MAY_ACCEPT: False,
    wire.REFUSAL: "NOT_WAITING",
}
ROW = {"kind": "Requested", "at": "2026-12-05T12:00:00+00:00", "values": {"text": "a"}}


@pytest.fixture
def read(caller, instance, token, read_body):
    def got(**changes):
        work = read_body[wire.WORKS][0] | changes
        instance.replies(200, read_body | {wire.WORKS: [work]})
        return caller.read(token)

    return got


def test_a_work_is_given_whole(read):
    answer = read(**{wire.PLACE: PLACE, wire.ENTRIES: [ROW]})
    assert answer.taken is Taken.STORED
    [work] = answer.works
    assert (work.work, work.client, work.member) == (WORK, "client-1", "member-1")
    assert work.place == Place(
        stage="Decide",
        round=1,
        finished=False,
        stopped=False,
        cancelled=False,
        closed=False,
        may_accept=False,
        refusal="NOT_WAITING",
    )
    [row] = work.entries
    assert row["values"]["text"] == "a"
    [version] = work.versions
    assert (version.work, version.number, version.may_answer, version.refusal) == (
        WORK,
        1,
        True,
        None,
    )
    assert version.fingerprint == fingerprint(VERSION)
    assert version.content == VERSION.content()


def test_a_work_not_yet_in_the_flow_has_no_place(read):
    [work] = read().works
    assert work.place is None


def test_what_the_read_gives_is_frozen(read):
    [work] = read(**{wire.ENTRIES: [ROW]}).works
    with pytest.raises(dataclasses.FrozenInstanceError):
        work.__setattr__("work", "another")
    assert type(work.entries[0]) is MappingProxyType
    assert type(work.entries[0]["values"]) is MappingProxyType
    assert type(work.versions) is tuple


def test_changing_the_content_given_changes_nothing_held(read):
    [work] = read().works
    [version] = work.versions
    version.content["restatement"] = "something else"
    assert version.content == VERSION.content()
    assert version.fingerprint == fingerprint(VERSION)


def test_an_unread_work_is_given_by_name_and_why(caller, instance, token, read_body):
    instance.replies(200, read_body | {wire.UNREAD: [{wire.WORK: "w-2", wire.WHY: "A_SECRET"}]})
    answer = caller.read(token)
    assert answer.unread == (UnreadWork(work="w-2", why="A_SECRET"),)
    assert type(answer.works[0]) is Work
