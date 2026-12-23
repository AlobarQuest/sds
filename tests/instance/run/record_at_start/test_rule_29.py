"""Rule 29, the instance's start: it runs only on a record migrated to what its code needs, or one
release ahead, which is a release's way back. A record it can't read is couldn't check, and never
said to be unmigrated."""

import pytest
from sqlalchemy import text

from sds.instance.run import COULDNT_CHECK, REFUSES_TO_START
from tests.instance.run.record_at_start.conftest import say_the_last_migration_is

REFUSED = "the instance refuses to start on its record"
UNCHECKED = "the instance couldn't check its record, so it doesn't start"


def test_rule_29_the_instance_refuses_to_start_on_a_record_with_no_migration(
    new_database, start_on
):
    code, handed, [logged] = start_on(new_database())
    assert (code, handed, logged["event"]) == (REFUSES_TO_START, [], REFUSED)
    assert "migrations" in logged["why"]


def test_rule_29_the_instance_starts_on_a_record_one_release_ahead(new_database, start_on):
    database = new_database().in_service()
    say_the_last_migration_is(database, "0003_next")
    code, handed, [logged] = start_on(database)
    assert (code, len(handed), logged["event"]) == (0, 1, "the instance started")


@pytest.mark.parametrize("name", ["0001_baseline", "0004_two_ahead", "not_ours", "0002_another"])
def test_rule_29_the_instance_refuses_to_start_on_any_other_record(new_database, start_on, name):
    database = new_database().in_service()
    say_the_last_migration_is(database, name)
    code, handed, [logged] = start_on(database)
    assert (code, handed, logged["event"]) == (REFUSES_TO_START, [], REFUSED)


@pytest.mark.parametrize("why", ["not granted", "gone"])
def test_rule_29_a_record_that_cant_be_read_is_couldnt_check(new_database, start_on, why):
    database = new_database().in_service()
    if why == "gone":
        database.close()
        database.server.run(f"ALTER DATABASE {database.name} RENAME TO {database.name}_gone")
    else:
        with database.engine("owner").begin() as connection:
            connection.execute(
                text(f"REVOKE ALL ON public.alembic_version FROM {database.server.running}")
            )
    try:
        code, handed, [logged] = start_on(database)
    finally:
        if why == "gone":
            database.server.run(f"ALTER DATABASE {database.name}_gone RENAME TO {database.name}")
    assert (code, handed, logged["event"]) == (COULDNT_CHECK, [], UNCHECKED)
    assert "couldn't be read" in logged["why"]
