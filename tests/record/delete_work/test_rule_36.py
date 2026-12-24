"""Rule 36, deleting a work: a held work's rows stay until its hold is lifted, since they're what
keeps SDS from trying the change again. A hold that can't be read is couldn't check. Each deletes
nothing."""

import json

import pytest

from sds.record.delete_work import COULDNT_CHECK, FAILED, PASSED
from sds.record.works_deleted import works_deleted_work
from tests.orchestrator.held_updates.conftest import closed, held, lifted, requested
from tests.record.delete_work.test_rule_25 import Typed

DELETIONS = works_deleted_work("client-a")
IS_HELD = "failed: the work is held, so nothing is deleted until you lift its hold"
UNREAD = "couldn't check: whether the work is held can't be read, so nothing is deleted"


@pytest.fixture
def a_record(new_database):
    return new_database().in_service()


def added(database, *entries):
    for entry in entries:
        database.record().add(entry)
    return database.rows("work-a")


@pytest.mark.parametrize("more", [(), (closed("work-a"),), (lifted("work-a", 2),)], ids=str)
def test_rule_36_a_held_work_is_deleted_only_once_its_hold_is_lifted(
    a_record, deleting, guard_refuses, more
):
    rows = added(a_record, requested("work-a"), held("work-a"), *more)
    code, logged = deleting(a_record, "work-a")
    assert (code, logged[-1]["event"]) == (FAILED, IS_HELD)
    assert a_record.rows("work-a") == rows
    assert a_record.rows(DELETIONS) == []
    assert guard_refuses(a_record) is True

    added(a_record, lifted("work-a"))
    assert deleting(a_record, "work-a")[0] == PASSED
    assert a_record.rows("work-a") == []


def test_rule_36_a_hold_added_after_the_rows_were_shown_still_refuses(a_record, deleting):
    added(a_record, requested("work-a"))
    typed = Typed("work-a\n", lambda: added(a_record, held("work-a")))
    code, logged = deleting(a_record, "work-a", typed=typed)
    assert (code, logged[-1]["event"]) == (FAILED, IS_HELD)
    assert len(a_record.rows("work-a")) == 2
    assert a_record.rows(DELETIONS) == []


@pytest.mark.parametrize("kind", ["Held", "Lifted"])
def test_rule_36_a_hold_that_cant_be_read_is_couldnt_check(
    a_record, deleting, guard_refuses, insert, kind
):
    added(a_record, requested("work-a"))
    with a_record.engine("owner").begin() as connection:
        body = json.dumps({"zz": "not a part of it"})
        insert(connection, "work-a", kind=kind, stage="Watch and report", body=body)
    code, logged = deleting(a_record, "work-a")
    assert (code, logged[-1]["event"]) == (COULDNT_CHECK, UNREAD)
    assert logged[-1]["error"] == "UnreadableEntryError"
    assert len(a_record.rows("work-a")) == 2
    assert a_record.rows(DELETIONS) == []
    assert guard_refuses(a_record) is True


def test_rule_36_another_entry_that_cant_be_read_keeps_no_work_from_being_deleted(
    a_record, deleting, insert
):
    added(a_record, requested("work-a"))
    with a_record.engine("owner").begin() as connection:
        insert(connection, "work-a", kind="NotAKind")
    assert deleting(a_record, "work-a")[0] == PASSED
