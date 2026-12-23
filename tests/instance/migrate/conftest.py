"""The two commands that act on the record as its owner, `sds-migrate-record` and
`sds-check-record-copy`, run on this run's own PostgreSQL
test server: a settings file naming a database of its own, and the owner's password on standard
input. The test server takes any password, so a test proves where the password goes, not that the
server checks it."""

import io
import json

import pytest
import structlog
from sqlalchemy import text

from sds.instance import check_record_copy, migrate_record
from sds.instance.outside_settings import (
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_OWNER_ROLE,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.record.copies import COPY
from sds.record.migrate import VERSIONS
from tests.instance.start.conftest import values
from tests.record.conftest import filled, new_database, next_migration, server

__all__ = ["filled", "new_database", "next_migration", "server", "values"]

OWNER_PASSWORD = "made-up-owner-password"
# Port 1 on this machine: nothing answers there.
NOTHING_ANSWERS = "1"


@pytest.fixture(autouse=True)
def structlog_as_it_was():
    """`main` configures structlog for the process; each test leaves it as it found it."""
    yield
    structlog.reset_defaults()


@pytest.fixture
def settings_for(tmp_path, values, server):
    """A settings file naming `database` on the test server, with the server's own two roles."""

    def write(database, **changed):
        record = {
            RECORD_HOST.name: f'"{server.url.host}"',
            RECORD_PORT.name: str(server.url.port or 5432),
            RECORD_DATABASE.name: f'"{database.name}"',
            RECORD_OWNER_ROLE.name: f'"{server.owner}"',
            RECORD_ROLE.name: f'"{server.running}"',
        }
        lines = {
            name: value for name, value in (values | record | changed).items() if value is not None
        }
        path = tmp_path / "configuration.toml"
        path.write_text("".join(f"{name} = {value}\n" for name, value in lines.items()))
        return path

    return write


@pytest.fixture
def migrating(capsys):
    """Runs the command on a settings file with `given` on its standard input, and gives its exit
    code and its log lines."""
    return _running(migrate_record.main, capsys)


@pytest.fixture
def checking(capsys):
    """Runs the check on a copy, as `migrating` runs the migrations."""
    return _running(check_record_copy.main, capsys)


def _running(main, capsys):
    def run(path, given=OWNER_PASSWORD, versions=(VERSIONS,)):
        code = main(["--settings", str(path)], given=io.StringIO(given), versions=versions)
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        return code, lines

    return run


@pytest.fixture
def owner_may_copy(server):
    """The owner's role may create a database, as the release's page lets it for the step."""
    server.run(f"ALTER ROLE {server.owner} CREATEDB")
    yield
    server.run(f"ALTER ROLE {server.owner} NOCREATEDB")


@pytest.fixture
def in_service(filled, new_database, owner_may_copy):
    """A record that holds every kind of entry, with its running part let in and nothing connected
    to it."""
    database = new_database(filled).in_service()
    database.close()
    return database


def everything_in(database):
    """Each row of the record's tables, as text, and the migration applied last. Nothing stays
    connected."""
    tables = ("record.entries", "record.member_entries", "public.alembic_version")
    with database.engine("owner").connect() as connection:
        held = {
            table: connection.execute(
                text(f'SELECT t::text FROM {table} t ORDER BY t::text COLLATE "C"')
            )
            .scalars()
            .all()
            for table in tables
        }
    database.close()
    return held


def copies_on(server):
    """The names of the copies this run's owner has: another run's are another owner's."""
    names = text(
        "SELECT datname FROM pg_database "
        "WHERE starts_with(datname, :copy) AND pg_get_userbyid(datdba) = :owner"
    )
    with server.engine.connect() as connection:
        return connection.execute(names, {"copy": COPY, "owner": server.owner}).scalars().all()
