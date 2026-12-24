"""The Warden's command that deletes one work's rows, run on a database of its own on this run's
PostgreSQL test server: a settings file naming it, the owner's password in a file, and the id the
Warden types on standard input. The test server takes any password, so a test proves where the
password goes, not that the server checks it."""

import io
import json
import secrets
from dataclasses import replace

import pytest
import structlog
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.orchestrator.entries import Held, Lifted
from sds.record.delete_work import main
from sds.record.samples import about_member, every_kind
from tests.instance.migrate.conftest import settings_for
from tests.instance.start.conftest import values

__all__ = ["settings_for", "values"]

OWNER_PASSWORD = "made-up-owner-password"
[LIFT] = [entry for entry in every_kind("any") if type(entry) is Lifted]
GUARD_ON = (
    "SELECT t.tgenabled FROM pg_trigger t WHERE t.tgname = 'refuse_change' "
    "AND t.tgrelid = 'record.entries'::regclass"
)


@pytest.fixture(autouse=True)
def structlog_as_it_was():
    """`main` configures structlog for the process; each test leaves it as it found it."""
    yield
    structlog.reset_defaults()


@pytest.fixture
def password_file(tmp_path):
    path = tmp_path / "owner-password"
    path.write_text(OWNER_PASSWORD + "\n")
    return path


def lift_every_hold(database, work):
    record = database.record("owner")
    held = [entry for entry in record.entries(work) if type(entry) is Held]
    for entry in held:
        record.add(replace(LIFT, work=work, round=entry.round))


@pytest.fixture
def two_works(new_database, member):
    """A database in service holding two works, each with every kind of entry and no hold,
    and entries about a member: the works' ids, and the database."""
    database = new_database().in_service()
    works = (f"work-{secrets.token_hex(6)}", f"work-{secrets.token_hex(6)}")
    for work in works:
        for entry in every_kind(work):
            database.record("owner").add(entry)
        lift_every_hold(database, work)
    for entry in about_member(member):
        database.member_record("owner").add(entry)
    return database, works


@pytest.fixture
def deleting(capsys, settings_for, password_file):
    """Runs the command on `database` for `work`, with `typed`, a stream, as what the Warden types
    (the work's id when it's None), and gives its exit code and its log lines."""

    def run(database, work, typed=None, password=None, settings=None):
        arguments = [
            "--settings",
            str(settings_for(database, **(settings or {}))),
            "--password-file",
            str(password or password_file),
            "--work",
            work,
        ]
        given = io.StringIO(f"{work}\n") if typed is None else typed
        code = main(arguments, typed=given)
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        return code, lines

    return run


@pytest.fixture
def guard_refuses():
    """Whether the record's guard on a work's entries is on, always, and refuses a delete."""

    def check(database):
        with database.engine("owner").begin() as connection:
            if connection.execute(text(GUARD_ON)).scalar_one() != "A":
                return False
            try:
                with connection.begin_nested():
                    connection.execute(text("DELETE FROM record.entries WHERE false"))
            except DBAPIError as refused:
                return getattr(refused.orig, "sqlstate", None) == "23000"
            return False

    return check
