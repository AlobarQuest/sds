"""Rule 21, the migrations command's part: run a second time, it changes nothing and still passes,
so a retry is always safe."""

from sqlalchemy import text

from sds.record.migrate import VERSIONS, are_applied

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
