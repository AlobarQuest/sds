"""Rule 26, the migration command: it fails, naming the right, when the running role holds one it
isn't meant to have, however it came by it, and takes none away. The rights every role has by
default aren't named."""

import secrets

import pytest
from sqlalchemy import text

from sds.instance.as_the_owner import COULDNT_CHECK, FAILED
from sds.record.access import rights_beyond

HOLDS_MORE = (
    "the running role holds rights it isn't meant to have: take each away, and run this again"
)


@pytest.fixture
def in_place(new_database):
    """A record in service, with a sequence, a function of each kind, and another schema."""
    database = new_database().in_service()
    ran(
        database,
        "CREATE SEQUENCE record.made_up",
        "CREATE SCHEMA other",
        "CREATE TABLE other.kept (x int)",
        "CREATE FUNCTION record.plain() RETURNS int LANGUAGE sql RETURN 1",
        "CREATE FUNCTION record.wipes() RETURNS void LANGUAGE sql SECURITY DEFINER"
        " AS 'DELETE FROM record.entries'",
        "REVOKE EXECUTE ON FUNCTION record.wipes() FROM PUBLIC",
    )
    return database


@pytest.fixture
def group(server):
    """Another role, which the running role may be put in, dropped with all it owns after."""
    name = f"{server.prefix}_group_{secrets.token_hex(3)}"
    server.run(f"CREATE ROLE {name} NOLOGIN")
    yield name
    server.run(f"DROP ROLE {name}")


def ran(database, *statements, role: str | None = "owner"):
    with database.engine(role).begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def beyond(database):
    with database.engine("owner").connect() as connection:
        return rights_beyond(connection, database.server.running)


def test_rule_26_a_role_that_only_reads_and_adds_is_passed(in_place, settings_for, migrating):
    assert beyond(in_place) == ()
    code, [logged] = migrating(settings_for(in_place))
    assert (code, logged["event"]) == (0, "the record's migrations and grants are applied")


GRANTS = {
    "UPDATE ON record.entries": "UPDATE on the table record.entries",
    "DELETE ON record.member_entries": "DELETE on the table record.member_entries",
    "TRUNCATE ON record.entries": "TRUNCATE on the table record.entries",
    "INSERT ON public.alembic_version": "INSERT on the table public.alembic_version",
    "SELECT ON other.kept": "SELECT on the table other.kept",
    "UPDATE (body) ON record.entries": "UPDATE on the column record.entries.body",
    "USAGE ON SEQUENCE record.made_up": "USAGE on the sequence record.made_up",
    "EXECUTE ON FUNCTION record.wipes()": (
        "EXECUTE on the function record.wipes, which runs as its owner"
    ),
    "CREATE ON SCHEMA record": "CREATE on the schema record",
    "USAGE ON SCHEMA other": "USAGE on the schema other",
    "CREATE ON DATABASE {name}": "CREATE on the database {name}",
}


@pytest.mark.parametrize("through", ["itself", "PUBLIC", "a role", "a role's role"])
@pytest.mark.parametrize("grant", GRANTS)
def test_rule_26_a_right_past_reading_and_adding_is_named(in_place, server, group, grant, through):
    holder = {"itself": server.running, "PUBLIC": "PUBLIC"}.get(through, group)
    said = GRANTS[grant].format(name=in_place.name)
    between = f"{group}_between"
    if through == "a role":
        server.run(f"GRANT {group} TO {server.running}")
    if through == "a role's role":
        # The running role would have to change to it first.
        server.run(f"CREATE ROLE {between} NOLOGIN ROLE {server.running}")
        server.run(f"GRANT {group} TO {between} WITH INHERIT FALSE")
    try:
        ran(in_place, f"GRANT {grant.format(name=in_place.name)} TO {holder}")
        assert beyond(in_place) == (said if through == "itself" else f"{said}, through {holder}",)
    finally:
        if holder == group:
            ran(in_place, f"REVOKE {grant.format(name=in_place.name)} FROM {group}")
        server.run(f"DROP ROLE IF EXISTS {between}")


def test_rule_26_a_right_it_may_give_to_others_is_named(in_place, server):
    ran(in_place, f"GRANT SELECT ON record.entries TO {server.running} WITH GRANT OPTION")
    assert beyond(in_place) == ("SELECT on the table record.entries, and may give it to others",)


def test_rule_26_a_plain_function_given_to_the_role_alone_is_named(in_place, server):
    ran(in_place, f"GRANT EXECUTE ON FUNCTION record.plain() TO {server.running}")
    assert beyond(in_place) == ("EXECUTE on the function record.plain",)


@pytest.mark.parametrize("right", ["SET", "ALTER SYSTEM"])
@pytest.mark.parametrize("through", ["itself", "a role"])
def test_rule_26_a_right_on_a_setting_of_the_server_is_named(
    in_place, server, group, right, through
):
    holder = server.running if through == "itself" else group
    if through == "a role":
        server.run(f"GRANT {group} TO {server.running}")
    server.run(f"GRANT {right} ON PARAMETER log_statement TO {holder}")
    said = f"{right} on the server setting log_statement"
    try:
        assert beyond(in_place) == (said if through == "itself" else f"{said}, through {group}",)
    finally:
        server.run(f"REVOKE {right} ON PARAMETER log_statement FROM {holder}")


def test_rule_26_a_function_an_extension_made_that_runs_as_its_owner_is_named(in_place):
    """PostgreSQL notes an extension's rights where it notes its own, by another type."""
    ran(
        in_place,
        "GRANT EXECUTE ON FUNCTION record.wipes() TO PUBLIC",
        "INSERT INTO pg_init_privs SELECT oid, 'pg_proc'::regclass, 0, 'e', proacl FROM pg_proc"
        " WHERE oid = 'record.wipes'::regproc",
        role=None,
    )
    assert beyond(in_place) == (
        "EXECUTE on the function record.wipes, which runs as its owner, through PUBLIC",
    )


@pytest.mark.parametrize(
    ("statement", "said"),
    [
        ("ALTER TABLE record.entries OWNER TO {running}", "owns the table record.entries"),
        ("ALTER SEQUENCE record.made_up OWNER TO {running}", "owns the sequence record.made_up"),
        ("ALTER FUNCTION record.plain() OWNER TO {running}", "owns the function record.plain"),
        ("ALTER SCHEMA other OWNER TO {running}", "owns the schema other"),
        ("ALTER DATABASE {name} OWNER TO {running}", "owns the database {name}"),
    ],
)
def test_rule_26_what_the_role_owns_is_named(in_place, server, statement, said):
    names = {"running": server.running, "name": in_place.name}
    ran(in_place, statement.format(**names), role=None)
    assert said.format(**names) in beyond(in_place)


@pytest.mark.parametrize(
    ("option", "said"),
    [
        ("SUPERUSER", "is a superuser"),
        ("BYPASSRLS", "passes over row security"),
        ("CREATEROLE", "may make roles"),
        ("CREATEDB", "may make databases"),
        ("REPLICATION", "may copy the whole server"),
    ],
)
@pytest.mark.parametrize("through", ["itself", "a role"])
def test_rule_26_what_the_role_may_do_everywhere_is_named(
    in_place, server, group, option, said, through
):
    holder = server.running if through == "itself" else group
    if through == "a role":
        server.run(f"GRANT {group} TO {server.running}")
    server.run(f"ALTER ROLE {holder} {option}")
    try:
        assert beyond(in_place) == (said if through == "itself" else f"{said}, through {group}",)
    finally:
        server.run(f"ALTER ROLE {holder} NO{option}")


def test_rule_26_a_role_of_postgresqls_own_is_named(in_place, server):
    server.run(f"GRANT pg_write_all_data TO {server.running}")
    try:
        assert beyond(in_place) == ("is one of PostgreSQL's own roles, through pg_write_all_data",)
    finally:
        server.run(f"REVOKE pg_write_all_data FROM {server.running}")


def test_rule_26_a_role_it_belongs_to_that_holds_nothing_is_passed(in_place, server, group):
    server.run(f"GRANT {group} TO {server.running}")
    assert beyond(in_place) == ()


def test_rule_26_the_command_fails_naming_each_right_and_takes_none_away(
    in_place, server, settings_for, migrating
):
    ran(
        in_place,
        f"GRANT UPDATE ON record.entries TO {server.running}",
        "GRANT DELETE ON record.entries TO PUBLIC",
    )
    path = settings_for(in_place)
    for _ in range(2):
        code, [logged] = migrating(path)
        assert (code, logged["event"], logged["role"]) == (FAILED, HOLDS_MORE, server.running)
        assert logged["rights"] == [
            "DELETE on the table record.entries, through PUBLIC",
            "UPDATE on the table record.entries",
        ]


def test_rule_26_rights_that_cant_be_read_are_couldnt_check(
    in_place, settings_for, migrating, monkeypatch
):
    monkeypatch.setattr("sds.record.access._GRANTED", text("SELECT zz FROM record.not_there"))
    code, [logged] = migrating(settings_for(in_place))
    assert (code, logged["error"]) == (COULDNT_CHECK, "ProgrammingError")
    assert logged["event"] == "couldn't check: the running role's rights can't be read"
