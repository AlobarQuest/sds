"""Rule 29, the record's part: migrations are tried on a copy, and no entry is lost or changed."""

import shutil

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.checks.result import Answer
from sds.record import migration_check
from sds.record.access import let_read_and_add
from sds.record.copies import mark_as_copy
from sds.record.errors import NotACopyError, UnreadableEntryError
from sds.record.migrate import VERSIONS, downgrade, migrate
from sds.record.migration_check import check_migrations, every_entry, every_work_entry
from sds.record.postgres_record import PostgresRecord
from sds.record.samples import about_member, every_kind
from tests.record.conftest import FILLED_MEMBERS

# The start of the baseline, which says the two names that Alembic reads and reaches its operations.
START = (VERSIONS / "0001_baseline.py").read_text().partition("ACTOR_KINDS")[0]
UPGRADE = """
def upgrade():
    for statement in {statements!r}:
        op.execute(statement)
"""
OPEN = "ALTER TABLE record.entries DISABLE TRIGGER refuse_change"
CLOSE = "ALTER TABLE record.entries ENABLE ALWAYS TRIGGER refuse_change"
LAST = "work = 'work-b' AND number = (SELECT max(number) FROM record.entries WHERE work = 'work-b')"
OPEN_MEMBERS = "ALTER TABLE record.member_entries DISABLE TRIGGER refuse_change"
CLOSE_MEMBERS = "ALTER TABLE record.member_entries ENABLE ALWAYS TRIGGER refuse_change"
LAST_ABOUT = (
    "client = 'client-b' AND number = "
    "(SELECT max(number) FROM record.member_entries WHERE client = 'client-b')"
)
ENTRIES = 2 * len(every_kind("any")) + sum(len(about_member(m)) for m in FILLED_MEMBERS)


@pytest.fixture
def copy(filled, new_database):
    database = new_database(filled)
    mark_as_copy(database.engine("owner"))
    database.close()
    return database


@pytest.fixture
def next_migration(tmp_path):
    def write(*statements):
        start = START.replace('"0001_baseline"', '"0003_next"')
        start = start.replace("None", '"0002_member_entries"')
        (tmp_path / "0003_next.py").write_text(start + UPGRADE.format(statements=statements))
        return (VERSIONS, tmp_path)

    return write


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE record.other (x int)",
        "ALTER TABLE record.entries ADD COLUMN extra text",
        "CREATE INDEX other ON record.entries (at)",
        "ALTER TABLE record.entries ALTER COLUMN number TYPE numeric",
    ],
)
def test_rule_29_a_migration_that_keeps_every_entry_is_passed(copy, next_migration, statement):
    result = check_migrations(copy.address("owner"), next_migration(statement))
    assert result.answer is Answer.PASSED, result
    assert result.examined == f"{ENTRIES} entries"


BROKEN = {
    "drops the last": f"DELETE FROM record.entries WHERE {LAST}",
    "drops the first": "DELETE FROM record.entries WHERE work = 'work-a' AND number = 1",
    "drops one work": "DELETE FROM record.entries WHERE work = 'work-a'",
    "drops all": "TRUNCATE record.entries",
    "changes a body": "UPDATE record.entries SET body = replace(body::text, 'done', 'not')::json",
    "changes an actor": f"UPDATE record.entries SET by_name = 'x' WHERE {LAST}",
    "changes a time": f"UPDATE record.entries SET at = at + interval '1 us' WHERE {LAST}",
    "changes a zone": f"UPDATE record.entries SET zone = '+01:00' WHERE {LAST}",
    "changes a round": f"UPDATE record.entries SET round = 9 WHERE {LAST}",
    "changes a kind": "UPDATE record.entries SET kind = 'Accepted', stage = 'Release', "
    "by_kind = 'a person at the client' WHERE work = 'work-b' AND number = 1",
    "reorders": "UPDATE record.entries SET number = 100 WHERE work = 'work-a' AND number = 1",
    "moves to other work": f"UPDATE record.entries SET work = 'work-c' WHERE {LAST}",
    "adds one": "INSERT INTO record.entries (work, kind, stage, round, name, by_kind, by_name, at,"
    " zone, body) SELECT work, kind, stage, 7, name, by_kind, by_name, at, zone, body "
    f"FROM record.entries WHERE {LAST}",
    "makes one unreadable": f"UPDATE record.entries SET kind = 'Other' WHERE {LAST}",
}


@pytest.mark.parametrize("name", BROKEN)
def test_rule_29_a_migration_that_loses_or_changes_an_entry_is_failed(copy, next_migration, name):
    result = check_migrations(copy.address("owner"), next_migration(OPEN, BROKEN[name], CLOSE))
    assert result.answer is Answer.FAILED, result


def test_rule_29_the_reason_does_not_repeat_what_an_entry_holds(copy, next_migration):
    changed = "UPDATE record.entries SET body = '{\"reason\": \"a-secret\"}' WHERE kind = 'Stopped'"
    result = check_migrations(copy.address("owner"), next_migration(OPEN, changed, CLOSE))
    assert result.answer is Answer.FAILED
    assert "a-secret" not in str(result)
    assert "work-a" in result.reason and "Stopped" in result.reason


def test_rule_29_a_database_that_is_not_marked_as_a_copy_is_left_alone(
    filled, new_database, next_migration
):
    database = new_database(filled)
    result = check_migrations(
        database.address("owner"), next_migration("CREATE TABLE record.other (x int)")
    )
    assert result.answer is Answer.COULDNT_CHECK
    assert "isn't marked as a copy" in result.reason
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SELECT to_regclass('record.other')")).scalar() is None


def test_rule_29_a_copy_of_a_copy_is_not_marked(copy, new_database, next_migration):
    result = check_migrations(
        new_database(copy).address("owner"), next_migration("CREATE TABLE record.other (x int)")
    )
    assert "isn't marked as a copy" in result.reason


def test_rule_29_a_database_in_use_is_not_marked_and_not_checked(copy, filled, next_migration):
    with filled.engine("owner").connect() as connection:
        connection.execute(text("SELECT 1"))
        with pytest.raises(NotACopyError, match="is in use"):
            mark_as_copy(filled.engine())
    filled.close()
    with copy.engine("owner").connect() as connection:
        connection.execute(text("SELECT 1"))
        result = check_migrations(copy.address("owner"), next_migration("SELECT 1"))
    assert result.answer is Answer.COULDNT_CHECK
    assert "is in use" in result.reason


@pytest.mark.parametrize("marked", [False, True])
def test_rule_29_a_record_in_service_is_never_a_copy_even_when_it_is_idle(
    copy, filled, new_database, next_migration, marked
):
    """A record in service lets its running part in, and a copy lets in only its owner."""
    database = copy if marked else new_database(filled)
    with database.engine("owner").begin() as connection:
        let_read_and_add(connection, database.server.running)
    with pytest.raises(NotACopyError, match="in service"):
        mark_as_copy(database.engine("owner"))
    database.close()
    result = check_migrations(
        database.address("owner"), next_migration("CREATE TABLE record.other (x int)")
    )
    assert result.answer is Answer.COULDNT_CHECK
    assert ("in service" if marked else "isn't marked") in result.reason
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SELECT to_regclass('record.other')")).scalar() is None


def test_rule_29_nothing_else_changes_the_copy_while_it_is_checked(
    copy, insert, server, next_migration
):
    """What's added after the entries are read would show as a difference, or hide one."""
    refused = []

    def read_and_try_to_add(connection):
        read = every_entry(connection)
        with pytest.raises(DBAPIError) as held, copy.engine("owner").begin() as other:
            other.execute(text("SET LOCAL lock_timeout = '50ms'"))
            insert(other, "work-a", round=9)
        refused.append(getattr(held.value.orig, "sqlstate", None))
        copy.close()
        return read

    result = check_migrations(
        copy.address("owner"), next_migration("SELECT 1"), read_before=read_and_try_to_add
    )
    assert refused == ["55P03"]
    assert result.answer is Answer.PASSED, result


def test_rule_29_a_copy_that_cannot_be_reached_is_couldnt_check(copy, next_migration):
    address = copy.address("owner").replace(copy.name, f"{copy.name}_gone")
    result = check_migrations(address, next_migration("SELECT 1"))
    assert result.answer is Answer.COULDNT_CHECK
    assert check_migrations("nothing", ()).answer is Answer.COULDNT_CHECK


def test_rule_29_a_copy_with_an_entry_that_cannot_be_read_is_couldnt_check(copy, next_migration):
    with copy.engine("owner").begin() as connection:
        connection.execute(text(OPEN))
        connection.execute(text("UPDATE record.entries SET kind = 'Other' WHERE number = 1"))
    copy.close()
    result = check_migrations(copy.address("owner"), next_migration("SELECT 1"))
    assert result.answer is Answer.COULDNT_CHECK


def test_rule_29_a_copy_with_no_entries_is_couldnt_check(new_database, next_migration):
    database = new_database().migrated()
    mark_as_copy(database.engine("owner"))
    database.close()
    result = check_migrations(database.address("owner"), next_migration("SELECT 1"))
    assert result.answer is Answer.COULDNT_CHECK


def test_rule_29_no_migration_to_apply_is_couldnt_check(copy):
    result = check_migrations(copy.address("owner"), (VERSIONS,))
    assert result.answer is Answer.COULDNT_CHECK
    assert "no migration" in result.reason


def test_rule_29_a_migration_that_stops_is_couldnt_check_and_not_repeated(copy, next_migration):
    result = check_migrations(
        copy.address("owner"),
        next_migration("INSERT INTO record.entries (work) VALUES ('a-secret')"),
    )
    assert result.answer is Answer.COULDNT_CHECK
    assert "a-secret" not in str(result)


def test_rule_29_a_record_that_is_gone_after_the_migrations_is_not_passed(copy, next_migration):
    result = check_migrations(copy.address("owner"), next_migration("DROP TABLE record.entries"))
    assert result.answer is Answer.COULDNT_CHECK


def test_rule_29_a_release_that_stores_it_another_way_reads_before_in_its_old_way(
    copy, next_migration
):
    """The reader from before the change is given, and the two are compared as entries."""
    renamed = next_migration("ALTER TABLE record.entries RENAME TO kept")

    def read_renamed(connection):
        connection.execute(text("ALTER TABLE record.kept RENAME TO entries"))
        return every_entry(connection)

    result = check_migrations(
        copy.address("owner"), renamed, read_before=every_entry, read_after=read_renamed
    )
    assert result.answer is Answer.PASSED, result


def test_rule_29_an_entry_that_cannot_be_read_after_is_failed(copy, next_migration):
    def unreadable(connection):
        raise UnreadableEntryError("work-a: an entry can't be read")

    result = check_migrations(
        copy.address("owner"), next_migration("SELECT 1"), read_after=unreadable
    )
    assert result.answer is Answer.FAILED


def test_rule_29_the_check_reads_every_work(copy):
    with copy.engine("owner").connect() as connection:
        read = every_entry(connection)
    about = tuple(entry for member in FILLED_MEMBERS for entry in about_member(member))
    assert read == every_kind("work-a") + every_kind("work-b") + about
    assert migration_check.__doc__


MEMBERS_BROKEN = {
    "drops the last": f"DELETE FROM record.member_entries WHERE {LAST_ABOUT}",
    "drops one member": "DELETE FROM record.member_entries WHERE client = 'client-a'",
    "drops all": "TRUNCATE record.member_entries",
    "changes what happened": "UPDATE record.member_entries SET body = "
    "replace(body::text, 'backup', 'restore')::json",
    "changes a name": f"UPDATE record.member_entries SET name = 'x' WHERE {LAST_ABOUT}",
    "changes a reporter": f"UPDATE record.member_entries SET by_name = 'x' WHERE {LAST_ABOUT}",
    "changes a time": f"UPDATE record.member_entries SET at = at + interval '1 us' "
    f"WHERE {LAST_ABOUT}",
    "reorders": "UPDATE record.member_entries SET number = 100 "
    "WHERE client = 'client-a' AND number = 1",
    "moves to another client": f"UPDATE record.member_entries SET client = 'client-c' "
    f"WHERE {LAST_ABOUT}",
    "moves to another member": f"UPDATE record.member_entries SET member = 'member-2' "
    f"WHERE {LAST_ABOUT}",
    "adds one": "INSERT INTO record.member_entries (client, member, kind, name, by_kind, by_name,"
    " at, zone, body) SELECT client, member, kind, 'another', by_kind, by_name, at, zone, body "
    f"FROM record.member_entries WHERE {LAST_ABOUT}",
    "makes one unreadable": f"UPDATE record.member_entries SET kind = 'Other' WHERE {LAST_ABOUT}",
}


@pytest.mark.parametrize("name", MEMBERS_BROKEN)
def test_rule_29_a_migration_that_loses_or_changes_an_entry_about_a_member_is_failed(
    copy, next_migration, name
):
    statements = (OPEN_MEMBERS, MEMBERS_BROKEN[name], CLOSE_MEMBERS)
    result = check_migrations(copy.address("owner"), next_migration(*statements))
    assert result.answer is Answer.FAILED, result


def test_rule_29_a_migration_that_drops_the_entries_about_members_is_not_passed(
    copy, next_migration
):
    result = check_migrations(
        copy.address("owner"), next_migration("DROP TABLE record.member_entries")
    )
    assert result.answer is Answer.COULDNT_CHECK, result


def test_rule_29_a_record_from_before_members_comes_through_their_migration_whole(
    new_database, tmp_path
):
    """A copy of a record at the baseline, read the baseline's way, is migrated by the release."""
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    shutil.copy(VERSIONS / "0001_baseline.py", baseline)
    database = new_database()
    migrate(database.engine("owner"), (baseline,))
    with database.engine("owner").connect() as connection:
        found = connection.execute(text("SELECT to_regclass('record.member_entries')"))
        assert found.scalar() is None
    for work in ("work-a", "work-b"):
        for entry in every_kind(work):
            PostgresRecord(database.engine("owner")).add(entry)
    mark_as_copy(database.engine("owner"))
    database.close()
    result = check_migrations(database.address("owner"), (VERSIONS,), read_before=every_work_entry)
    assert result.answer is Answer.PASSED, result
    assert result.examined == f"{2 * len(every_kind('any'))} entries"
    with database.engine("owner").connect() as connection:
        assert every_entry(connection) == every_kind("work-a") + every_kind("work-b")


def test_rule_29_a_record_from_before_members_read_the_new_way_is_couldnt_check(
    new_database, tmp_path
):
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    shutil.copy(VERSIONS / "0001_baseline.py", baseline)
    database = new_database()
    migrate(database.engine("owner"), (baseline,))
    PostgresRecord(database.engine("owner")).add(every_kind("work-a")[0])
    mark_as_copy(database.engine("owner"))
    database.close()
    result = check_migrations(database.address("owner"), (VERSIONS,))
    assert result.answer is Answer.COULDNT_CHECK, result


def test_rule_29_going_down_is_refused_when_it_loses_an_entry_about_a_member(new_database, member):
    database = new_database().in_service()
    entry = about_member(member)[0]
    database.member_record().add(entry)
    with pytest.raises(RuntimeError, match="loses"):
        downgrade(database.engine("owner"))
    assert database.member_record().entries(member) == (entry,)
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SELECT to_regclass('record.member_entries')")).scalar()
