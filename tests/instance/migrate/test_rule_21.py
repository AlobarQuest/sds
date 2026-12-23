"""Rule 21, the migrations command's part: run a second time, it changes nothing and still passes,
so a retry is always safe."""

from sqlalchemy import text

from sds.record.copies import copy_name
from sds.record.migrate import VERSIONS, are_applied
from tests.instance.migrate.conftest import copies_on

APPLIED = text("SELECT version_num FROM alembic_version")


def test_rule_21_a_second_run_of_the_migrations_command_does_no_harm(
    new_database, settings_for, migrating
):
    database = new_database()
    path = settings_for(database)
    assert migrating(path)[0] == 0
    with database.engine("owner").connect() as connection:
        before = connection.execute(APPLIED).all()
    assert migrating(path)[0] == 0
    with database.engine("running").connect() as connection:
        assert are_applied(connection, (VERSIONS,)) is True
        assert connection.execute(APPLIED).all() == before


def test_rule_21_the_check_on_a_copy_is_safe_to_run_again_after_one_that_was_stopped(
    in_service, settings_for, checking, next_migration, server
):
    """A run that was killed leaves its copy, which the next run drops first."""
    server.run(f"CREATE DATABASE {copy_name(in_service.name)} OWNER {server.owner}")
    versions = next_migration("CREATE TABLE record.other (x int)")
    path = settings_for(in_service)
    assert [checking(path, versions=versions)[0] for _ in range(2)] == [0, 0]
    assert copies_on(server) == []
