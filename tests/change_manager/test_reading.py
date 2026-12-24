"""The reads give what the caller asked for as its own frozen values: one work's name, member,
entries, place, and versions, or an unread work by name and why, on a page and alone. A place or a
version whose `may_*` disagrees with whether its refusal is none couldn't check."""

import dataclasses
from types import MappingProxyType

import pytest

from sds.change_manager.caller import Place, UnreadWork, Work
from sds.change_manager.reading import NotItsForm, one_work_of
from sds.instance.web import wire
from sds.intake.answers import Taken
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.change_manager.conftest import WORK, read_page, read_work

PLACE = {
    wire.STAGE: "Decide",
    wire.ROUND: 1,
    wire.FINISHED: False,
    wire.STOPPED: False,
    wire.CANCELLED: False,
    wire.CLOSED: False,
    wire.MERGED_BUT_NOT_DEPLOYED: False,
    wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: False,
    wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: None,
    wire.MAY_ACCEPT: False,
    wire.REFUSAL: "NOT_WAITING",
    wire.MAY_DO: [],
}
ROW = {"kind": "Requested", "at": "2026-12-05T12:00:00+00:00", "values": {"text": "a"}}


@pytest.fixture
def read(caller, instance, token, work_body):
    def got(**changes):
        instance.replies(200, work_body | {wire.WORK: work_body[wire.WORK] | changes})
        return read_work(caller, token)

    return got


def test_a_work_is_given_whole(read):
    answer = read(**{wire.PLACE: PLACE, wire.ENTRIES: [ROW]})
    assert answer.taken is Taken.STORED
    work = answer.given
    assert (work.work, work.client, work.member) == (WORK, "client-1", "member-1")
    assert work.place == Place(
        stage="Decide",
        round=1,
        finished=False,
        stopped=False,
        cancelled=False,
        closed=False,
        merged_but_not_deployed=False,
        setting_changed_but_not_deployed=False,
        runs_while_the_branch_catches_up=None,
        may_accept=False,
        refusal="NOT_WAITING",
        may_do=(),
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
    work = read().given
    assert work.place is None


def test_what_the_read_gives_is_frozen(read):
    work = read(**{wire.ENTRIES: [ROW]}).given
    with pytest.raises(dataclasses.FrozenInstanceError):
        work.__setattr__("work", "another")
    assert type(work.entries[0]) is MappingProxyType
    assert type(work.entries[0]["values"]) is MappingProxyType
    assert type(work.versions) is tuple


def test_changing_the_content_given_changes_nothing_held(read):
    work = read().given
    [version] = work.versions
    version.content["restatement"] = "something else"
    assert version.content == VERSION.content()
    assert version.fingerprint == fingerprint(VERSION)


def test_an_unread_work_is_given_by_name_and_why(caller, instance, token, read_body):
    read_body[wire.UNREAD] = [{wire.WORK: "w-2", wire.WHY: "A_SECRET"}]
    instance.replies(200, read_body)
    unread = UnreadWork(work="w-2", why="A_SECRET")
    assert read_work(caller, token, "w-2").given == unread
    page = read_page(caller, token).given
    assert page.unread == (unread,)
    assert [work.work for work in page.works] == [WORK]


@pytest.mark.parametrize(("may", "refusal"), [(True, "NOT_WAITING"), (False, None)])
def test_a_place_whose_may_accept_disagrees_with_its_refusal_couldnt_check(work_body, may, refusal):
    work_body[wire.WORK][wire.PLACE] = PLACE | {wire.MAY_ACCEPT: may, wire.REFUSAL: refusal}
    with pytest.raises(NotItsForm, match=f"^work {WORK}'s place: "):
        one_work_of(work_body, WORK)


@pytest.mark.parametrize(("may", "refusal"), [(True, "ANSWERED"), (False, None)])
def test_a_version_whose_may_answer_disagrees_with_its_refusal_couldnt_check(
    work_body, may, refusal
):
    work_body[wire.WORK][wire.VERSIONS][0] |= {wire.MAY_ANSWER: may, wire.REFUSAL: refusal}
    with pytest.raises(NotItsForm, match=f"^work {WORK}'s version 1: "):
        one_work_of(work_body, WORK)


@pytest.mark.parametrize(("may", "refusal"), [(True, None), (False, "NOT_WAITING")])
def test_a_place_and_a_version_whose_may_agrees_with_its_refusal_are_read(work_body, may, refusal):
    work = work_body[wire.WORK]
    work[wire.PLACE] = PLACE | {wire.MAY_ACCEPT: may, wire.REFUSAL: refusal}
    work[wire.VERSIONS][0] |= {wire.MAY_ANSWER: may, wire.REFUSAL: refusal}
    read = one_work_of(work_body, WORK)
    assert isinstance(read, Work)
    assert read.place is not None
    assert (read.place.may_accept, read.place.refusal) == (may, refusal)
    assert (read.versions[0].may_answer, read.versions[0].refusal) == (may, refusal)
