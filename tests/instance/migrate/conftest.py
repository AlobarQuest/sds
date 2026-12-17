"""The command that applies the record's migrations and grants, run on this run's own PostgreSQL
test server: a settings file naming a database of its own, and the owner's password on standard
input. The test server takes any password, so a test proves where the password goes, not that the
server checks it."""

import io
import json

import pytest
import structlog

from sds.instance.migrate_record import main
from sds.instance.outside_settings import (
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_OWNER_ROLE,
    RECORD_PORT,
    RECORD_ROLE,
)
from tests.instance.start.conftest import values
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server", "values"]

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

    def run(path, given=OWNER_PASSWORD):
        code = main(["--settings", str(path)], given=io.StringIO(given))
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        return code, lines

    return run
