"""Each deletion leaves one entry that says so, added in the deletion's own transaction: with it, or
nothing is deleted. What reads the record's works passes over it."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

import sds.record.postgres_record
import sds.record.work_deletion
from sds.instance.runner import _moves
from sds.record.delete_work import COULDNT_CHECK, FAILED, PASSED
from sds.record.postgres_record import PostgresWorkList
from sds.record.read_the_record import read_one_work
from sds.record.work_deletion import Deleted, Deletion, delete_shown, shown
from sds.record.works_deleted import WorkDeleted, works_deleted_work
from tests.record.reading.conftest import PORTFOLIO, RecordInPages, a_page

# The client's name in the settings file each test's command reads.
NAME = works_deleted_work("client-a")


def deletions(database, name=NAME):
    return database.record().entries(name)


def read_alone(pages, work):
    return read_one_work(pages, PORTFOLIO, work)


def test_a_deletion_leaves_one_entry_with_its_count_and_time_and_nothing_of_the_work(
    two_works, deleting
):
    database, (work, _) = two_works
    count = len(database.rows(work))
    before = datetime.now(UTC)
    assert deleting(database, work)[0] == PASSED
    [entry] = deletions(database)
    assert type(entry) is WorkDeleted
    assert entry.entries == count
    assert before <= entry.deleted_at == entry.at <= datetime.now(UTC)
    [(name, body)] = database.rows(NAME, "name, body")
    assert (name, body) == (entry.deleted_at.isoformat(), {"entries": count})
    assert work not in json.dumps([list(map(str, row)) for row in database.rows(NAME)])


def test_two_deletions_leave_two_entries_that_no_list_page_or_runner_takes_for_work(
    two_works, deleting
):
    database, works = two_works
    counts = [len(database.rows(work)) for work in works]
    for work in works:
        assert deleting(database, work)[0] == PASSED
    assert [entry.entries for entry in deletions(database)] == counts

    pages = RecordInPages(database.engine("running"))
    page = a_page(pages)
    assert (page.works, page.waiting, page.unread, page.exposures) == ((), (), (), ())
    assert read_alone(pages, NAME) is None
    listed = PostgresWorkList(database.engine("running"))
    assert listed.works() == (NAME,)
    assert not _moves(NAME)


def test_an_entry_that_cant_be_added_undoes_the_deletion(two_works, deleting, guard_refuses):
    database, (work, _) = two_works
    rows = database.rows(work)
    with database.engine("owner").begin() as connection:
        connection.execute(
            text("ALTER TABLE record.entries ADD CHECK (kind <> 'WorkDeleted') NOT VALID")
        )
    code, logged = deleting(database, work)
    assert (code, logged[-1]["error"]) == (FAILED, "NotAddedError")
    assert logged[-1]["event"] == "failed: a step failed, so nothing is deleted"
    assert database.rows(work) == rows
    assert deletions(database) == ()
    assert guard_refuses(database) is True


def test_an_entry_that_holds_a_secrets_shape_is_refused_as_any_other_is(
    two_works, deleting, monkeypatch
):
    """The entry goes in through the record's one path, whose first check this is."""
    database, (work, _) = two_works
    rows = database.rows(work)

    def refuses(entry):
        raise RuntimeError("zz-screened")

    monkeypatch.setattr(sds.record.postgres_record, "screen", refuses)
    code, logged = deleting(database, work)
    assert (code, logged[-1]["error"]) == (FAILED, "RuntimeError")
    assert database.rows(work) == rows


@pytest.mark.parametrize("answers", [(False,), (RuntimeError("zz"),)], ids=["no", "raises"])
def test_a_guard_that_doesnt_refuse_again_leaves_no_entry(
    two_works, deleting, monkeypatch, answers
):
    database, (work, _) = two_works
    rows = database.rows(work)

    def guard(connection):
        [answer] = answers
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(sds.record.work_deletion, "guard_refuses", guard)
    assert deleting(database, work)[0] == FAILED
    assert database.rows(work) == rows
    assert deletions(database) == ()


def test_a_deletion_at_the_time_of_another_is_undone_and_not_left_unsaid(new_database, insert):
    """An entry equal to one the record holds isn't added again, so the second would leave none."""
    database = new_database().in_service()
    with database.engine("owner").begin() as connection:
        for work in ("work-a", "work-b"):
            insert(connection, work)
    engine = database.engine("owner")
    at = datetime(2026, 12, 24, 12, tzinfo=UTC)

    def delete(work, at):
        with engine.connect() as connection:
            held = shown(connection, work)
        return delete_shown(engine, held, "client-a", lambda: at)

    assert delete("work-a", at).answer is Deleted.PASSED
    refused = delete("work-b", at)
    assert refused == Deletion(
        Deleted.FAILED, "the deletion's entry wasn't added, so nothing is deleted"
    )
    assert len(database.rows("work-b")) == 1
    assert delete("work-b", at + timedelta(microseconds=1)).answer is Deleted.PASSED
    assert len(deletions(database)) == 2


def test_a_database_that_ends_the_transaction_as_the_entry_is_added_is_couldnt_check(
    two_works, server, deleting, monkeypatch
):
    database, (work, _) = two_works
    rows = database.rows(work)
    add = sds.record.work_deletion.add_within

    def cut_off(connection, entry):
        pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
        server.run(f"SELECT pg_terminate_backend({pid})")
        return add(connection, entry)

    monkeypatch.setattr(sds.record.work_deletion, "add_within", cut_off)
    code, logged = deleting(database, work)
    assert (code, logged[-1]["error"]) == (COULDNT_CHECK, "NotAddedError")
    assert database.rows(work) == rows
    assert deletions(database) == ()
