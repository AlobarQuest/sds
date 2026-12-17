"""`main`, the console script `sds-migrate-record`: applies the record's migrations as its owner,
and lets the running role read and add (rule 28), then exits. The instance never migrates: its role
may only read and add.

It reads the instance's settings file `--settings` names, and refuses to start on a bad one,
naming it (rule 20): the record's host, port, database, owner role, and running role are its
settings. The owner's password comes on standard input, never on the command line or in the
environment, and goes into the connection's parameters as it's opened, never into the database's
address or a log line (rule 23). Without one it refuses to start. A refusal is exit code 2.

Otherwise it connects as the owner, runs `sds.record.migrate.migrate` and
`sds.record.access.let_read_and_add` for the running role, and exits 0. Each is safe to run again
(rule 21): the migrations already applied are skipped, and a grant made again changes nothing. A
record it can't reach is couldn't check, exit 3, and a step that fails is failed, exit 1, each
named by the error's type alone (build quality 2). Every log line is one JSON object on stdout.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final, TextIO

import structlog
from sqlalchemy import URL, Engine, event
from sqlalchemy.exc import OperationalError

from sds.identity_and_secrets.values import SecretValue
from sds.instance.json_logs import configure_logging
from sds.instance.outside_settings import (
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_OWNER_ROLE,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.record.access import let_read_and_add
from sds.record.engine import open_engine
from sds.record.migrate import migrate

LOG = structlog.get_logger(__name__)

FAILED: Final = 1
REFUSES_TO_START: Final = 2
COULDNT_CHECK: Final = 3


def main(argv: Sequence[str] | None = None, *, given: TextIO | None = None) -> int:
    """`given` is where the owner's password is read from: standard input, or a test's text."""
    parser = argparse.ArgumentParser(
        prog="sds-migrate-record",
        description="Apply the record's migrations and grants. The owner's password is read from "
        "standard input.",
    )
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the command refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    password = _password((given or sys.stdin).read())
    if password is None:
        LOG.error("the command refuses to start: no owner's password on standard input")
        return REFUSES_TO_START
    engine = _owners_engine(settings, password)
    try:
        return _apply(engine, settings.value_of(RECORD_ROLE))
    finally:
        engine.dispose()


def _password(text: str) -> SecretValue | None:
    """The password, without the one line end a pipe may add, or None when there isn't one."""
    try:
        return SecretValue(text.removesuffix("\n"))
    except ValueError:
        # Not swallowed: no password is an answer, and the caller refuses to start on it.
        return None


def password_into(password: SecretValue, parameters: dict[str, Any]) -> None:
    parameters["password"] = password.reveal()


def _owners_engine(settings: Settings, password: SecretValue) -> Engine:
    address = URL.create(
        "postgresql",
        username=settings.value_of(RECORD_OWNER_ROLE),
        host=settings.value_of(RECORD_HOST),
        port=settings.value_of(RECORD_PORT),
        database=settings.value_of(RECORD_DATABASE),
    )
    engine = open_engine(address.render_as_string())

    @event.listens_for(engine, "do_connect")
    def _with_the_password(dialect, connection_record, arguments, parameters) -> None:
        password_into(password, parameters)

    return engine


def _apply(engine: Engine, running_role: str) -> int:
    try:
        with engine.connect():
            pass
    except OperationalError as error:
        # Not swallowed: couldn't check, named by the error's type, since its message can hold
        # the database's address.
        LOG.error(
            "couldn't check: the record's database couldn't be reached", error=type(error).__name__
        )
        return COULDNT_CHECK
    try:
        migrate(engine)
        with engine.begin() as connection:
            let_read_and_add(connection, running_role)
    except Exception as error:
        # Not swallowed: failed, named by the error's type alone, since its text can hold what a
        # statement was given.
        LOG.error("the migrations or grants failed", error=type(error).__name__)
        return FAILED
    LOG.info("the record's migrations and grants are applied")
    return 0
