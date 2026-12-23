"""`sds-check-record-copy` gives one of three answers on a copy of the record, and the copy is gone
after each."""

import pytest
from sqlalchemy import text

from sds.instance.as_the_owner import COULDNT_CHECK, FAILED, REFUSES_TO_START
from sds.record import copies
from sds.record.copies import copy_name
from tests.instance.migrate.conftest import copies_on

GOOD = "ALTER TABLE record.entries ADD COLUMN extra text"
DROPS_ALL = (
    "ALTER TABLE record.entries DISABLE TRIGGER refuse_change",
    "DELETE FROM record.entries",
    "ALTER TABLE record.entries ENABLE ALWAYS TRIGGER refuse_change",
)


def test_a_migration_that_keeps_every_entry_is_passed_and_the_copy_is_gone(
    in_service, settings_for, checking, next_migration, server
):
    code, [logged] = checking(settings_for(in_service), versions=next_migration(GOOD))
    assert (code, logged["answer"]) == (0, "passed")
    assert logged["examined"].endswith(" entries")
    assert copies_on(server) == []


def test_a_migration_that_loses_entries_is_failed_and_the_copy_is_gone(
    in_service, settings_for, checking, next_migration, server
):
    code, [logged] = checking(settings_for(in_service), versions=next_migration(*DROPS_ALL))
    assert (code, logged["answer"]) == (FAILED, "failed")
    assert "became" in logged["reason"]
    assert copies_on(server) == []


def test_a_migration_that_stops_is_couldnt_check_and_the_copy_is_gone(
    in_service, settings_for, checking, next_migration, server
):
    code, [logged] = checking(settings_for(in_service), versions=next_migration("SELECT zz_none()"))
    assert (code, logged["answer"]) == (COULDNT_CHECK, "couldn't check")
    assert "zz_none" not in str(logged)
    assert copies_on(server) == []


def test_a_record_in_use_is_couldnt_check_and_says_so(
    in_service, settings_for, checking, next_migration
):
    with in_service.engine("running").connect() as connection:
        connection.execute(text("SELECT 1"))
        code, [logged] = checking(settings_for(in_service), versions=next_migration(GOOD))
    assert code == COULDNT_CHECK
    assert "something is connected to the record's database" in logged["reason"]


def test_an_owner_that_may_not_create_a_database_is_couldnt_check_and_says_so(
    in_service, settings_for, checking, next_migration, server
):
    server.run(f"ALTER ROLE {server.owner} NOCREATEDB")
    code, [logged] = checking(settings_for(in_service), versions=next_migration(GOOD))
    assert code == COULDNT_CHECK
    assert "may not create a database" in logged["reason"]


def test_a_copy_that_cant_be_dropped_is_never_passed(
    in_service, settings_for, checking, next_migration, server, monkeypatch
):
    real, drops = copies._drop, []

    def only_the_first(beside, name):
        drops.append(name)
        if len(drops) == 1:
            return real(beside, name)
        copies._run(beside, "SELECT zz_no_such_thing()")

    monkeypatch.setattr(copies, "_drop", only_the_first)
    code, [logged] = checking(settings_for(in_service), versions=next_migration(GOOD))
    [left] = copies_on(server)
    server.run(f"DROP DATABASE {left}")
    assert code == COULDNT_CHECK
    assert left in logged["reason"] and "isn't dropped" in logged["reason"]


def test_a_copys_name_is_whole_and_its_records_own_however_long_the_records_is():
    """PostgreSQL cuts a name off at 63 bytes."""
    longest = "r" * 62
    names = {copy_name(record) for record in (f"{longest}a", f"{longest}b", "sds_record")}
    assert len(names) == 3
    assert all(len(name.encode()) <= 63 for name in names)


@pytest.mark.parametrize("state", ["nothing to apply", "no entry"])
def test_a_record_with_nothing_to_check_is_couldnt_check_and_says_why(
    state, in_service, new_database, settings_for, checking, next_migration, server
):
    if state == "no entry":
        empty = new_database().in_service()
        empty.close()
        code, [logged] = checking(settings_for(empty), versions=next_migration(GOOD))
        assert "holds no entry" in logged["reason"]
    else:
        code, [logged] = checking(settings_for(in_service))
        assert "no migration to apply" in logged["reason"]
    assert code == COULDNT_CHECK
    assert copies_on(server) == []


def test_no_password_refuses_to_start(in_service, settings_for, checking):
    code, [logged] = checking(settings_for(in_service), given="")
    assert code == REFUSES_TO_START
    assert "no owner's password" in logged["event"]
