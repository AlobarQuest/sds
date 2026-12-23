"""Rule 29, the migrations command's part: a change to how a record is stored is applied to a record
that holds entries only once it passed on a copy of that record."""

import shutil

import pytest
from sqlalchemy import text

from sds.instance.as_the_owner import COULDNT_CHECK, FAILED
from sds.record.migrate import VERSIONS, migrate
from sds.record.postgres_record import PostgresRecord
from sds.record.samples import every_kind
from tests.instance.migrate.conftest import copies_on, everything_in

GOOD = "CREATE TABLE record.other (x int)"
APPLIED = "the record's migrations and grants are applied"


def loosened(table, statement):
    return (
        f"ALTER TABLE {table} DISABLE TRIGGER refuse_change",
        statement,
        f"ALTER TABLE {table} ENABLE ALWAYS TRIGGER refuse_change",
    )


BAD = {
    "drops an entry about a work": loosened(
        "record.entries", "DELETE FROM record.entries WHERE work = 'work-b' AND number = 1"
    ),
    "changes an entry about a work": loosened(
        "record.entries", "UPDATE record.entries SET by_name = 'x' WHERE number = 2"
    ),
    "drops an entry about a member": loosened(
        "record.member_entries", "DELETE FROM record.member_entries WHERE number = 1"
    ),
    "changes an entry about a member": loosened(
        "record.member_entries", "UPDATE record.member_entries SET by_name = 'x' WHERE number = 1"
    ),
}


@pytest.mark.parametrize("name", BAD)
def test_rule_29_a_migration_that_loses_or_changes_an_entry_isnt_applied(
    in_service, settings_for, migrating, next_migration, server, name
):
    before = everything_in(in_service)
    code, logged = migrating(settings_for(in_service), versions=next_migration(*BAD[name]))
    assert code == FAILED
    assert [line["answer"] for line in logged if "answer" in line] == ["failed"]
    assert APPLIED not in [line["event"] for line in logged]
    assert everything_in(in_service) == before
    assert copies_on(server) == []


def test_rule_29_a_migration_that_passed_on_the_copy_is_applied(
    in_service, settings_for, migrating, next_migration, server
):
    before = everything_in(in_service)
    code, logged = migrating(settings_for(in_service), versions=next_migration(GOOD))
    assert code == 0
    assert [line.get("answer") for line in logged] == ["passed", None]
    assert logged[-1]["event"] == APPLIED
    after = everything_in(in_service)
    assert after.pop("public.alembic_version") == ["(0003_next)"]
    before.pop("public.alembic_version")
    assert after == before
    assert copies_on(server) == []


def test_rule_29_a_check_that_couldnt_be_made_applies_nothing(
    in_service, settings_for, migrating, next_migration, server
):
    server.run(f"ALTER ROLE {server.owner} NOCREATEDB")
    before = everything_in(in_service)
    code, _logged = migrating(settings_for(in_service), versions=next_migration(GOOD))
    assert code == COULDNT_CHECK
    assert everything_in(in_service) == before


def test_rule_29_no_argument_can_say_the_check_passed(in_service, settings_for, migrating):
    from sds.instance import migrate_record

    path = str(settings_for(in_service))
    for claim in ("--checked", "--passed", "--force", "--skip-check"):
        with pytest.raises(SystemExit) as refused:
            migrate_record.main(["--settings", path, claim])
        assert refused.value.code == 2


def test_rule_29_an_empty_record_is_migrated_with_no_check(
    new_database, settings_for, migrating, next_migration
):
    """The owner's role may not create a database here, so a check would be couldn't check."""
    empty = new_database().in_service()
    empty.close()
    code, [logged] = migrating(settings_for(empty), versions=next_migration(GOOD))
    assert (code, logged["event"]) == (0, APPLIED)


def test_rule_29_a_record_from_before_entries_about_members_is_checked_and_migrated(
    new_database, settings_for, migrating, tmp_path, owner_may_copy
):
    baseline = tmp_path / "baseline"
    baseline.mkdir()
    shutil.copy(VERSIONS / "0001_baseline.py", baseline)
    database = new_database()
    migrate(database.engine("owner"), (baseline,))
    entry = every_kind("work-a")[0]
    PostgresRecord(database.engine("owner")).add(entry)
    database.close()
    code, logged = migrating(settings_for(database))
    assert (code, logged[0]["answer"], logged[0]["examined"]) == (0, "passed", "1 entries")
    assert database.record("owner").entries("work-a") == (entry,)


def test_rule_29_a_record_of_a_later_release_isnt_migrated(in_service, settings_for, migrating):
    with in_service.engine("owner").begin() as connection:
        connection.execute(text("UPDATE public.alembic_version SET version_num = '0003_next'"))
    in_service.close()
    code, logged = migrating(settings_for(in_service))
    assert code == COULDNT_CHECK
    assert "one release ahead" in logged[0]["reason"]
