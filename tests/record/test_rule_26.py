"""Rule 26, the record's part: the running part can read and add, and nothing more.

That holds for both tables, the entries about a work and the entries about a member.

It can also read Alembic's version table, so it can answer whether the record's migrations are
all applied, and it can't change that table.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.record.migrate import VERSIONS, are_applied
from sds.record.samples import about_member, every_kind

TABLES = text(
    "SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n "
    "ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f') "
    "AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')"
)
ABOUT = text(
    "SELECT rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls "
    "FROM pg_roles WHERE rolname = :role"
)
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")


def test_rule_26_the_running_part_reads_and_adds_and_holds_nothing_else(database):
    with database.engine("running").connect() as connection:
        held = {
            (table, privilege)
            for table in connection.execute(TABLES).scalars()
            for privilege in PRIVILEGES
            if connection.execute(
                text("SELECT has_any_column_privilege(:table, :privilege)")
                if privilege in ("SELECT", "INSERT", "UPDATE", "REFERENCES")
                else text("SELECT has_table_privilege(:table, :privilege)"),
                {"table": table, "privilege": privilege},
            ).scalar_one()
        }
    assert held == {
        ("record.entries", "SELECT"),
        ("record.entries", "INSERT"),
        ("record.member_entries", "SELECT"),
        ("record.member_entries", "INSERT"),
        ("public.alembic_version", "SELECT"),
    }


def test_rule_26_the_running_part_reads_which_migrations_are_applied(database):
    with database.engine("running").connect() as connection:
        assert are_applied(connection, (VERSIONS,)) is True


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO public.alembic_version (version_num) VALUES ('x')",
        "DELETE FROM public.alembic_version",
    ],
)
def test_rule_26_the_running_part_cannot_change_which_migrations_are_applied(
    state, database, statement
):
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        connection.execute(text(statement))
    assert state(refused) == "42501"
    with database.engine("running").connect() as connection:
        assert are_applied(connection, (VERSIONS,)) is True


def test_rule_26_the_running_parts_role_has_no_other_power(database):
    with database.engine("running").connect() as connection:
        about = connection.execute(ABOUT, {"role": database.server.running}).one()
        assert not any(about)
        for schema in ("record", "public"):
            statement = text("SELECT has_schema_privilege(:schema, 'CREATE')")
            assert connection.execute(statement, {"schema": schema}).scalar_one() is False
        statement = text("SELECT count(*) FROM pg_auth_members WHERE member = to_regrole(:role)")
        role = {"role": database.server.running}
        assert connection.execute(statement, role).scalar_one() == 0


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE record.entries SET by_name = 'x'",
        "DELETE FROM record.entries",
        "TRUNCATE record.entries",
        "INSERT INTO record.entries SELECT * FROM record.entries "
        "ON CONFLICT (work, number) DO UPDATE SET by_name = 'x'",
        "MERGE INTO record.entries e USING record.entries f ON e.work = f.work "
        "WHEN MATCHED THEN DELETE",
        "SELECT 1 FROM record.entries FOR UPDATE",
        "ALTER TABLE record.entries ADD COLUMN x int",
        "ALTER TABLE record.entries DROP COLUMN body",
        "ALTER TABLE record.entries DISABLE TRIGGER ALL",
        "ALTER TABLE record.entries DISABLE TRIGGER refuse_change",
        "ALTER TABLE record.entries OWNER TO CURRENT_USER",
        "DROP TRIGGER refuse_change ON record.entries",
        "DROP TABLE record.entries",
        "DROP SCHEMA record CASCADE",
        "CREATE TABLE record.other (x int)",
        "CREATE RULE r AS ON DELETE TO record.entries DO INSTEAD NOTHING",
        "CREATE TRIGGER t BEFORE INSERT ON record.entries "
        "EXECUTE FUNCTION suppress_redundant_updates_trigger()",
        "CREATE OR REPLACE FUNCTION record.refuse_change() RETURNS trigger LANGUAGE plpgsql "
        "AS 'BEGIN RETURN NULL; END'",
        "SET session_replication_role = replica",
        "UPDATE public.alembic_version SET version_num = 'x'",
    ],
)
def test_rule_26_the_running_part_is_refused(state, database, record, work, statement):
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        connection.execute(text(statement))
    assert state(refused) == "42501"
    assert record.entries(work) == entries


def test_rule_26_the_running_part_cannot_become_the_owner(state, database):
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        connection.execute(text(f"SET ROLE {database.server.owner}"))
    assert state(refused) == "42501"


def test_rule_26_a_table_of_its_own_does_not_stand_in_for_the_records(database, insert, work):
    """A role can make a temporary table, which PostgreSQL looks in first for a bare name."""
    with database.engine("running").begin() as connection:
        connection.execute(text("CREATE TEMP TABLE entries (work text, number int)"))
        connection.execute(text("INSERT INTO pg_temp.entries VALUES (:work, 41)"), {"work": work})
        insert(connection, work)
        connection.execute(text("DROP TABLE pg_temp.entries"))
    assert database.rows(work, "number") == [(1,)]


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE record.member_entries SET by_name = 'x'",
        "UPDATE record.member_entries SET body = '{}'",
        "DELETE FROM record.member_entries",
        "TRUNCATE record.member_entries",
        "INSERT INTO record.member_entries SELECT * FROM record.member_entries "
        "ON CONFLICT (client, member, number) DO UPDATE SET by_name = 'x'",
        "MERGE INTO record.member_entries e USING record.member_entries f ON e.name = f.name "
        "WHEN MATCHED THEN DELETE",
        "SELECT 1 FROM record.member_entries FOR UPDATE",
        "ALTER TABLE record.member_entries ADD COLUMN x int",
        "ALTER TABLE record.member_entries DISABLE TRIGGER refuse_change",
        "ALTER TABLE record.member_entries DISABLE TRIGGER give_member_number",
        "DROP TRIGGER refuse_change ON record.member_entries",
        "DROP TABLE record.member_entries",
        "CREATE OR REPLACE FUNCTION record.give_member_number() RETURNS trigger "
        "LANGUAGE plpgsql AS 'BEGIN RETURN NULL; END'",
    ],
)
def test_rule_26_the_running_part_cannot_change_or_remove_an_entry_about_a_member(
    state, database, member_record, member, statement
):
    entries = about_member(member)
    for entry in entries:
        member_record.add(entry)
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        connection.execute(text(statement))
    assert state(refused) == "42501"
    assert member_record.entries(member) == entries
