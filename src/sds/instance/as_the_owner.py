"""What the two commands that act on the record as its owner share: `sds-migrate-record` and
`sds-check-record-copy`.

Each reads the instance's settings file `--settings` names, and refuses to start on a bad one,
naming it (rule 20): the record's host, port, database, owner role, and running role are its
settings. The owner's password comes on standard input, never on the command line or in the
environment, and goes into the connection's parameters as it's opened, never into the database's
address or a log line (rule 23). Without one it refuses to start. A refusal is exit code 2, and
couldn't check is 3. Every log line is one JSON object on stdout.
"""

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Final, TextIO

import structlog
from sqlalchemy import Engine

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.values import SecretValue
from sds.instance.json_logs import configure_logging
from sds.instance.outside import record_engine
from sds.instance.outside_settings import RECORD_DATABASE, RECORD_OWNER_ROLE
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.record.engine import MIGRATION_STATEMENT_LIMIT
from sds.record.migration_check import check_on_a_copy

LOG = structlog.get_logger(__name__)

FAILED: Final = 1
REFUSES_TO_START: Final = 2
COULDNT_CHECK: Final = 3
EXIT_CODES: Final = {
    Answer.PASSED: 0,
    Answer.FAILED: FAILED,
    Answer.COULDNT_CHECK: COULDNT_CHECK,
}
PASSWORD: Final = "The owner's password is read from standard input."


@dataclass(frozen=True)
class Owner:
    """The record's owner, on the server the settings name."""

    settings: Settings
    password: SecretValue

    def open(self, database: str) -> Engine:
        return record_engine(
            self.settings,
            self.settings.value_of(RECORD_OWNER_ROLE),
            partial(put_password, self.password),
            statement_limit=MIGRATION_STATEMENT_LIMIT,
            database=database,
        )

    def check_on_a_copy(self, versions: Sequence[Path]) -> Result:
        """The check of rule 29, with its answer logged."""
        result = check_on_a_copy(self.open, self.settings.value_of(RECORD_DATABASE), versions)
        say = LOG.info if result.answer is Answer.PASSED else LOG.error
        say(
            "the migrations were tried on a copy of the record",
            answer=result.answer.value,
            examined=result.examined,
            reason=result.reason,
        )
        return result


def the_owner(
    prog: str, description: str, argv: Sequence[str] | None, given: TextIO | None
) -> Owner | None:
    """The owner, or None for a refusal, which is logged. `given` is where the owner's password is
    read from: standard input, or a test's text."""
    parser = argparse.ArgumentParser(prog=prog, description=f"{description} {PASSWORD}")
    parser.add_argument("--settings", type=Path, required=True, help="the configuration file")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the command refuses to start on its settings", problems=list(refusal.problems))
        return None
    configure_logging(settings.value_of(INSTANCE_NAME))
    password = _password((given or sys.stdin).read())
    if password is None:
        LOG.error("the command refuses to start: no owner's password on standard input")
        return None
    return Owner(settings, password)


def _password(text: str) -> SecretValue | None:
    """The password, without the one line end a pipe may add, or None when there isn't one."""
    try:
        return SecretValue(text.removesuffix("\n"))
    except ValueError:
        # Not swallowed: no password is an answer, and the caller refuses to start on it.
        return None


def put_password(password: SecretValue, parameters: dict[str, Any]) -> None:
    parameters["password"] = password.reveal()
