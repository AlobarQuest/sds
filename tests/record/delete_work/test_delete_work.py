"""The command's other answers: a record it can't reach is couldn't check; a work the record holds
no rows of, or a guard that doesn't refuse again, is failed with nothing deleted; and settings or a
password it can't read refuse to start."""

import pytest

import sds.record.work_deletion
from sds.instance.outside_settings import RECORD_PORT
from sds.record.delete_work import COULDNT_CHECK, FAILED, REFUSES_TO_START
from tests.instance.migrate.conftest import NOTHING_ANSWERS


def test_a_record_that_doesnt_answer_is_couldnt_check(two_works, deleting):
    database, (work, _) = two_works
    code, [logged] = deleting(database, work, settings={RECORD_PORT.name: NOTHING_ANSWERS})
    assert code == COULDNT_CHECK
    assert logged["event"] == "couldn't check: no connection to the record's database as its owner"
    assert logged["error"] == "OperationalError"


def test_a_work_with_no_rows_is_failed_and_asks_nothing(two_works, deleting):
    database, _ = two_works
    code, [logged] = deleting(database, "work-the-record-never-held", typed=None)
    assert code == FAILED
    assert logged["event"] == "failed: the record holds no rows of the work"


def test_a_guard_that_doesnt_refuse_again_undoes_the_delete(
    two_works, deleting, guard_refuses, monkeypatch
):
    database, (work, _) = two_works
    rows = database.rows(work)
    monkeypatch.setattr(sds.record.work_deletion, "guard_refuses", lambda connection: False)
    code, logged = deleting(database, work)
    assert code == FAILED
    assert (
        logged[-1]["event"]
        == "failed: the guard doesn't refuse a change again, so nothing is deleted"
    )
    assert database.rows(work) == rows
    assert guard_refuses(database) is True


@pytest.mark.parametrize("written", [None, "", "\n", " made-up-owner-password"])
def test_a_password_file_that_cant_be_read_refuses_to_start(two_works, deleting, tmp_path, written):
    database, (work, _) = two_works
    path = tmp_path / "no-password"
    if written is not None:
        path.write_text(written)
    code, [logged] = deleting(database, work, password=path)
    assert code == REFUSES_TO_START
    assert logged["event"] == "the command refuses to start: no owner's password in its file"
    assert database.rows(work) != []


def test_settings_it_cant_read_refuse_to_start(two_works, deleting):
    database, (work, _) = two_works
    code, [logged] = deleting(database, work, settings={RECORD_PORT.name: '"not a port"'})
    assert code == REFUSES_TO_START
    assert logged["event"] == "the command refuses to start on its settings"
