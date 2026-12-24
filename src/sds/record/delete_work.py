"""`python -m sds.record.delete_work`: the Warden's separate way to delete one work's rows from the
record (rule 28). `docs/operations/delete-work.md` says when the Warden runs it.

It reads the instance's settings file `--settings` names, and refuses to start on a bad one, naming
it (rule 20): the record's host, port, database, and owner role are its settings. The owner's
password is read from the file `--password-file` names, never from the command line or the
environment, and goes into the connection's parameters as it's opened, never into an address or a
log line (rule 23). Without one it refuses to start. A refusal is exit code 2.

Otherwise it reads the rows of the work `--work` names and logs what it will delete: the work, its
first entry's kind and name, and its rows' count by kind (rule 25). It asks the Warden to type the
work's id back, on standard input, and deletes nothing unless the line typed is exactly that id.
Then `sds.record.work_deletion` deletes those rows as the owner, with the guard off for that
transaction alone, and adds the entry that says so, under the client the settings name. Passed, exit
0, is deleted with the guard refusing a change again; failed, exit 1, is nothing deleted, as for a
held work until its hold is lifted, or a guard that doesn't refuse after; couldn't check, exit 3, is
a record it can't connect to, or a hold it can't read. Every log line is one JSON object on stdout,
and names an error by its type alone.
"""

import argparse
import sys
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Final, TextIO

import structlog
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from sds.identity_and_secrets.values import SecretValue
from sds.instance.as_the_owner import put_password
from sds.instance.json_logs import configure_logging
from sds.instance.outside import record_engine
from sds.instance.outside_settings import CLIENT_NAME, RECORD_OWNER_ROLE
from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.record.work_deletion import Deleted, delete_shown, shown

LOG = structlog.get_logger(__name__)

PASSED: Final = 0
FAILED: Final = 1
REFUSES_TO_START: Final = 2
COULDNT_CHECK: Final = 3
CODES: Final = {
    Deleted.PASSED: PASSED,
    Deleted.FAILED: FAILED,
    Deleted.COULDNT_CHECK: COULDNT_CHECK,
}
SHOWN: Final = "the rows the command will delete"
ASK: Final = "Type the work's id to delete its rows, or anything else to delete nothing: "


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m sds.record.delete_work",
        description="Delete one work's rows from the record, as its owner (rule 28).",
    )
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    parser.add_argument(
        "--password-file", type=Path, required=True, help="the file holding the owner's password"
    )
    parser.add_argument("--work", required=True, help="the id of the work whose rows to delete")
    return parser


def main(argv: Sequence[str] | None = None, *, typed: TextIO | None = None) -> int:
    """`typed` is where the Warden's typed id is read from: standard input, or a test's text."""
    arguments = parser().parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the command refuses to start on its settings", problems=list(refusal.problems))
        return REFUSES_TO_START
    password = _password(arguments.password_file)
    if password is None:
        LOG.error("the command refuses to start: no owner's password in its file")
        return REFUSES_TO_START
    engine = record_engine(
        settings, settings.value_of(RECORD_OWNER_ROLE), partial(put_password, password)
    )
    try:
        client = settings.value_of(CLIENT_NAME)
        return _delete(engine, arguments.work, client, typed or sys.stdin)
    finally:
        engine.dispose()


def _password(path: Path) -> SecretValue | None:
    """The password, without the one line end a file may end with, or None when there isn't one."""
    try:
        return SecretValue(path.read_text().removesuffix("\n"))
    except (OSError, UnicodeDecodeError, ValueError):
        # Not swallowed: no password is an answer, and the caller refuses to start on it.
        return None


def _delete(engine: Engine, work: str, client: str, typed: TextIO) -> int:
    try:
        with engine.connect() as connection:
            held = shown(connection, work)
    except OperationalError as error:
        # Not swallowed: couldn't check, named by the error's type, since its message can hold
        # the database's address.
        LOG.error(
            "couldn't check: no connection to the record's database as its owner",
            error=type(error).__name__,
        )
        return COULDNT_CHECK
    if held.rows == 0:
        LOG.error("failed: the record holds no rows of the work", work=work)
        return FAILED
    LOG.info(
        SHOWN,
        work=held.work,
        first_kind=held.first_kind,
        first_name=held.first_name,
        kinds=held.kinds,
        rows=held.rows,
    )
    print(ASK, end="", file=sys.stderr, flush=True)
    if typed.readline().removesuffix("\n") != work:
        LOG.error("failed: the id typed isn't the work's, so nothing is deleted", work=work)
        return FAILED
    deletion = delete_shown(engine, held, client)
    log = LOG.info if deletion.answer is Deleted.PASSED else LOG.error
    log(f"{deletion.answer.value}: {deletion.reason}", work=work, error=deletion.error)
    return CODES[deletion.answer]


if __name__ == "__main__":
    sys.exit(main())
