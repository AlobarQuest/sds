"""The "read the record" path: a page of one client's works, and each work whole, with its proposal
versions and whether the client may answer each now."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import text
from structlog.testing import capture_logs

from sds.decide.answering import CantAnswer
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Cancelled, Moved, Proposed, Stopped
from sds.orchestrator.exposures import exposure_work
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
from sds.record.read_the_record import (
    NOT_NAMED,
    ShownWork,
    Unreadable,
    UnreadWork,
    read_one_work,
)
from sds.record.record_backups import RecordBackedUp, record_backups_work
from sds.record.samples import VERSION, VERSION_2, every_kind
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.works_deleted import WorkDeleted, works_deleted_work
from tests.decide.conftest import proposed, requested
from tests.orchestrator.conftest import START
from tests.record.reading.conftest import (
    EVERYONE,
    PORTFOLIO,
    THEIR_WORDS,
    asked_for,
    requested_by_another,
    something_happened,
)


def only(works):
    [work] = works
    return work


def refusals(work):
    return [version.refusal for version in work.versions]


def test_an_empty_record_gives_no_work(read):
    assert read() == ()


def test_a_work_is_given_whole_with_its_member_and_where_it_stands(read, record, make_flow):
    asked_for(make_flow("work-a"))
    work = only(read())
    assert type(work) is ShownWork
    assert work.work == "work-a"
    assert work.member == MemberName("client-1", "member-1")
    assert work.entries == record.entries("work-a")
    assert work.place is not None
    assert (work.place.stage, work.place.round) == (Stage.DECIDE, 1)


def test_a_clients_works_come_newest_first_by_when_their_first_entry_was_added(read, make_flow):
    asked_for(make_flow("work-b", START + timedelta(hours=1)))
    asked_for(make_flow("work-a", START + timedelta(hours=2)))
    asked_for(make_flow("work-c", START))
    assert [work.work for work in read()] == ["work-a", "work-b", "work-c"]


def test_works_whose_first_entries_were_added_at_once_come_by_name(read, make_flow):
    asked_for(make_flow("work-b"))
    asked_for(make_flow("work-a"))
    assert [work.work for work in read()] == ["work-a", "work-b"]


def test_a_version_at_decide_may_be_answered_and_is_given_by_its_stored_content(read, make_flow):
    asked_for(make_flow("work-a"))
    [version] = only(read()).versions
    assert version.number == 1
    assert version.content == VERSION.content()
    assert version.fingerprint == fingerprint(VERSION)
    assert version.refusal is None


def test_the_fingerprint_is_computed_from_the_stored_version(read, record, make_flow):
    asked_for(make_flow("work-a"))
    [stored] = [entry for entry in record.entries("work-a") if type(entry) is Proposed]
    [version] = only(read()).versions
    assert version.fingerprint == fingerprint(stored.version)


def test_each_version_is_given_in_the_order_added(read, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    flow.run_to(Stage.PROPOSE)
    flow.record.add(proposed(flow))
    flow.record.add(proposed(flow, number=2, version=VERSION_2))
    flow.run_to(Stage.DECIDE)
    versions = only(read()).versions
    assert [(v.number, v.fingerprint) for v in versions] == [
        (1, fingerprint(VERSION)),
        (2, fingerprint(VERSION_2)),
    ]
    assert [v.refusal for v in versions] == [None, None]


def test_work_something_happened_to_start_cant_be_answered_before_decide_asks(read, make_flow):
    something_happened(make_flow("work-a"))
    assert refusals(only(read())) == [CantAnswer.NOT_ASKED]


def test_work_something_happened_to_start_may_be_answered_once_decide_asks(read, make_flow):
    something_happened(make_flow("work-a"), asked=True)
    assert refusals(only(read())) == [None]


def test_a_version_before_decide_cant_be_answered(read, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    flow.run_to(Stage.PROPOSE)
    flow.record.add(proposed(flow))
    assert refusals(only(read())) == [CantAnswer.NOT_AT_DECIDE]


def test_a_finished_work_is_given_and_cant_be_answered(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.run_accepted()
    work = only(read())
    assert work.place is not None and work.place.finished
    assert refusals(work) == [CantAnswer.FINISHED]
    assert work.entries == flow.record.entries("work-a")


def test_a_stopped_work_is_given_and_cant_be_answered(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.DECIDE,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="the Warden's stop",
        )
    )
    assert refusals(only(read())) == [CantAnswer.STOPPED]


def test_a_cancelled_work_is_given_and_cant_be_answered(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.DECIDE, round=1, by=flow.client, at=flow.now)
    )
    assert refusals(only(read())) == [CantAnswer.CANCELLED]


def test_a_work_whose_door_cant_be_read_gives_couldnt_read_for_its_version(read, make_flow):
    flow = make_flow("work-a")
    flow.stages[Stage.INTAKE].default_facts = False
    asked_for(flow)
    [refusal] = refusals(only(read()))
    assert type(refusal) is CouldntRead


def test_a_work_not_yet_in_the_flow_is_given_with_no_place(read, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    work = only(read())
    assert work.place is None
    assert work.versions == ()


HIDDEN = UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None)


def test_works_about_another_clients_member_are_a_line_each_with_nothing_of_theirs(
    read_page, make_flow
):
    asked_for(make_flow("work-mine"))
    requested_by_another(make_flow("work-theirs"))
    requested_by_another(make_flow("work-theirs-too"), client="client-1", member="member-9")
    with capture_logs() as logs:
        page = read_page()
    assert [work.work for work in page.works] == ["work-mine"]
    assert page.unread == (HIDDEN, HIDDEN)
    for theirs in ("work-theirs", "client-2", "member-9", THEIR_WORDS[:20]):
        assert theirs not in repr(page)
    assert sorted(log["work"] for log in logs) == ["work-theirs", "work-theirs-too"]


@pytest.mark.parametrize("client", ["client-1", "client-2"])
def test_a_foreign_work_that_cant_be_read_whole_isnt_named(read_page, insert, fresh, client):
    """Its request says whose it is, and another of its entries holds a secret's shape."""
    body = {"client": client, "member": "member-1", "text": "open invoices"}
    with fresh.engine("owner").begin() as connection:
        insert(
            connection,
            "work-b",
            kind="Requested",
            name="work-b",
            by_kind="a person at the client",
            body=json.dumps(body | {"text": f"use {SECRET_SAMPLES[0][1]}"}),
        )
    [unread] = read_page().unread
    named = UnreadWork(work="work-b", why=Unreadable.ENTRIES, error="SecretInEntryError")
    assert unread == (named if client == "client-1" else HIDDEN)


@pytest.mark.parametrize("client", ["client-1", "client-2"])
def test_a_foreign_work_with_a_row_that_cant_be_read_isnt_named(
    read_page, insert, fresh, make_flow, client
):
    """Its request can be read, and says whose it is."""
    requested_by_another(make_flow("work-b"), client=client)
    with fresh.engine("owner").begin() as connection:
        insert(connection, "work-b", kind="NotAKind")
    [unread] = read_page().unread
    named = UnreadWork(work="work-b", why=Unreadable.ENTRIES, error="UnreadableEntryError")
    assert unread == (named if client == "client-1" else HIDDEN)


@pytest.mark.parametrize("client", ["client-1", "client-2"])
def test_another_clients_notice_that_cant_be_read_isnt_named(read_page, insert, fresh, client):
    """Its name alone says whose it is."""
    notice = exposure_work(client, "a fact")
    with fresh.engine("owner").begin() as connection:
        insert(connection, notice, kind="NotAKind")
    [unread] = read_page().unread
    named = UnreadWork(work=notice, why=Unreadable.ENTRIES, error="UnreadableEntryError")
    assert unread == (named if client == "client-1" else HIDDEN)


def test_another_clients_notice_isnt_named_when_the_record_doesnt_answer(
    read_page, insert, fresh, pages, monkeypatch
):
    with fresh.engine("owner").begin() as connection:
        insert(connection, exposure_work("client-2", "a fact"), kind="NotAKind")

    def no_answer(work):
        raise TimeoutError(work)

    monkeypatch.setattr(pages, "entries", no_answer)
    assert read_page().unread == (HIDDEN,)


def test_another_clients_work_read_alone_is_unread_with_nothing_of_theirs(pages, make_flow):
    requested_by_another(make_flow("work-theirs"))
    answer = read_one_work(pages, PORTFOLIO, "work-theirs")
    assert type(answer) is Unread
    for theirs in ("work-theirs", "client-2", "open invoices"):
        assert theirs not in repr(answer)


def test_a_member_of_the_same_name_under_another_client_isnt_the_clients(read_page, make_flow):
    requested_by_another(make_flow("work-theirs"), client="client-2", member="member-1")
    assert read_page().unread == (HIDDEN,)


def test_members_that_cant_be_read_make_the_read_couldnt_check(read, make_flow):
    asked_for(make_flow("work-a"))
    answer = read(Unread("the settings are missing"))
    assert type(answer) is Unread
    assert "the settings are missing" in answer.reason


def test_members_that_arent_a_portfolio_make_the_read_couldnt_check(read):
    assert type(read(["member-1"])) is Unread


def test_a_work_whose_rows_cant_be_read_is_given_by_name_beside_a_readable_one(
    read, fresh, insert, make_flow
):
    asked_for(make_flow("work-a"))
    with fresh.engine("owner").begin() as connection:
        insert(connection, "work-b", kind="NotAKind")
    readable, unread = read()
    assert readable.work == "work-a"
    assert unread == UnreadWork(work="work-b", why=Unreadable.ENTRIES, error="UnreadableEntryError")


def test_a_work_whose_first_entry_isnt_a_request_or_a_reported_fact_is_given_by_name(
    read, record, make_flow
):
    asked_for(make_flow("work-a"))
    instance = make_flow("work-b").instance
    record.add(Moved(work="work-b", stage=Stage.INTAKE, round=1, by=instance, at=START))
    readable, unread = read()
    assert readable.work == "work-a"
    assert unread == UnreadWork(work="work-b", why=Unreadable.FIRST_ENTRY, error=None)
    assert "Moved" not in repr(unread)


def test_a_page_gives_its_unread_works_by_name(read, fresh, insert, make_flow):
    with fresh.engine("owner").begin() as connection:
        insert(connection, "work-b", kind="NotAKind")
        insert(connection, "work-a", kind="NotAKind")
    asked_for(make_flow("work-z"))
    assert [work.work for work in read()] == ["work-z", "work-a", "work-b"]


def test_a_record_whose_works_cant_be_listed_makes_the_read_couldnt_check(read, fresh):
    with fresh.engine("owner").begin() as connection:
        connection.execute(text("REVOKE SELECT ON record.entries FROM " + fresh.server.running))
    answer = read()
    assert type(answer) is Unread
    assert "ProgrammingError" in answer.reason


def test_a_version_proposed_in_another_round_than_decides_cant_be_answered(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(replace(proposed(flow, number=1, version=VERSION_2), round=2))
    assert refusals(only(read())) == [None, CantAnswer.NOT_AT_DECIDE]


def test_a_version_of_a_round_with_no_version_of_its_number_at_decide_cant_be_answered(
    read, make_flow
):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(replace(proposed(flow, number=2, version=VERSION_2), round=2))
    assert refusals(only(read())) == [None, CantAnswer.NOT_AT_DECIDE]


RECORDS_OWN = [(RecordBackedUp, record_backups_work), (WorkDeleted, works_deleted_work)]


@pytest.mark.parametrize(("kind", "name"), RECORDS_OWN)
def test_what_the_record_holds_of_itself_is_given_out_by_no_read(
    read, read_page, pages, record, make_flow, kind, name
):
    asked_for(make_flow("work-a"))
    [its] = [entry for entry in every_kind("any") if type(entry) is kind]
    work = name("client-1")
    record.add(replace(its, work=work))
    assert work in pages.page(1, EVERYONE).names

    assert only(read()).work == "work-a"
    page = read_page()
    assert (page.unread, page.exposures) == ((), ())
    assert read_one_work(pages, PORTFOLIO, work) is None


def test_the_records_own_backups_that_cant_be_read_are_given_by_name(read, fresh, insert):
    work = record_backups_work("client-1")
    with fresh.engine("owner").begin() as connection:
        insert(connection, work, kind="RecordBackedUp")
    unread = only(read())
    assert (type(unread), unread.work) == (UnreadWork, work)
