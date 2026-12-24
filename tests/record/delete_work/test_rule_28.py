"""Rule 28: the Warden's separate way deletes one work's rows, and nothing else; the guard refuses a
change again after it, whether it deleted or failed; and no operational path turns the guard off."""

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import sds
import sds.record.work_deletion
from sds.instance.outside_settings import RECORD_OWNER_ROLE
from sds.record.delete_work import FAILED, PASSED
from sds.record.works_deleted import works_deleted_work


def test_rule_28_the_wardens_command_deletes_one_works_rows_and_nothing_else(
    two_works, member, deleting, guard_refuses
):
    database, (wiped, kept) = two_works
    kept_rows, member_rows = database.rows(kept), database.member_rows(member)
    code, logged = deleting(database, wiped)
    assert code == PASSED
    assert logged[-1]["event"] == "passed: the work's rows are deleted, and the guard refuses again"
    assert database.rows(wiped) == []
    assert database.rows(kept) == kept_rows
    assert database.member_rows(member) == member_rows
    assert guard_refuses(database) is True


def test_rule_28_the_guard_refuses_after_a_failed_delete(
    two_works, deleting, guard_refuses, monkeypatch
):
    database, (work, _) = two_works
    rows = database.rows(work)

    def fails_after_the_guard_is_off(connection, work):
        raise RuntimeError("zz-a-step-failed")

    monkeypatch.setattr(sds.record.work_deletion, "_delete_rows", fails_after_the_guard_is_off)
    code, logged = deleting(database, work)
    assert code == FAILED
    assert logged[-1]["error"] == "RuntimeError"
    assert database.rows(work) == rows
    assert database.rows(works_deleted_work("client-a")) == []
    assert guard_refuses(database) is True


def test_rule_28_the_running_role_cant_turn_the_guard_off(two_works, guard_refuses):
    database, (work, _) = two_works
    with pytest.raises(DBAPIError), database.engine("running").begin() as connection:
        connection.execute(text("ALTER TABLE record.entries DISABLE TRIGGER refuse_change"))
        connection.execute(text("DELETE FROM record.entries WHERE work = :work"), {"work": work})
    assert database.rows(work) != []
    assert guard_refuses(database) is True


def test_rule_28_the_command_as_the_running_role_deletes_nothing(
    two_works, server, deleting, guard_refuses
):
    database, (work, _) = two_works
    rows = database.rows(work)
    code, _ = deleting(database, work, settings={RECORD_OWNER_ROLE.name: f'"{server.running}"'})
    assert code == FAILED
    assert database.rows(work) == rows
    assert guard_refuses(database) is True


def test_rule_28_only_the_wardens_way_turns_the_guard_off():
    """No operational part of SDS holds the statement that turns the guard off, or imports the
    Warden's way."""
    source = Path(sds.__file__).parent
    allowed = {Path(sds.record.work_deletion.__file__)}
    turning_off = {path for path in source.rglob("*.py") if "DISABLE TRIGGER" in path.read_text()}
    assert turning_off == allowed
    importing = {
        path
        for path in source.rglob("*.py")
        if "work_deletion" in path.read_text() and path not in allowed
    }
    assert importing == {source / "record" / "delete_work.py"}
