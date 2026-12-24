"""`main`, the console script `sds-migrate-record`: applies the record's migrations as its owner,
and lets the running role read and add (rule 28), then exits. The instance never migrates: its role
may only read and add.

It works as the record's owner, on its settings and password as `sds.instance.as_the_owner` reads
them. It runs `sds.record.migrate.migrate` and `sds.record.access.let_read_and_add` for the running
role, and exits 0. Each is safe to run again (rule 21): the migrations already applied are skipped,
and a grant made again changes nothing.

A record that holds entries and isn't at this code's last migration is migrated only once the
migrations passed on a copy of it (rule 29). This run makes that check itself, just before, so the
pass is always for this record and these migrations, and nothing given can stand in for it. When
it isn't passed, nothing is applied, and the exit is the check's: 1 for failed, 3 for couldn't
check. An empty record is migrated with no check.

Then it reads what the running role may do in the record's database, and fails, exit 1, when that's
more than reading and adding (rules 26 and 28), naming each right and whom the role holds it through
(`sds.record.access.rights_beyond`). It takes no right away: the Warden does, and runs this again.
The migrations and grants stay applied.

A record it can't connect to, whether it doesn't answer or refuses the owner's role or password, is
couldn't check, exit 3, and so is one, or a role's rights, that can't be read. A step that fails is
failed, exit 1. Each is named by the error's type alone (build quality 2).
"""

from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

import structlog
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from sds.checks.result import Answer
from sds.instance.as_the_owner import (
    COULDNT_CHECK,
    EXIT_CODES,
    FAILED,
    REFUSES_TO_START,
    Owner,
    the_owner,
)
from sds.instance.outside_settings import RECORD_DATABASE, RECORD_ROLE
from sds.record.access import let_read_and_add, rights_beyond
from sds.record.copies import holds_entries
from sds.record.migrate import VERSIONS, Standing, migrate, standing

LOG = structlog.get_logger(__name__)


def main(
    argv: Sequence[str] | None = None,
    *,
    given: TextIO | None = None,
    versions: Sequence[Path] = (VERSIONS,),
) -> int:
    """Only a test gives `given`, the text of standard input, or other `versions`."""
    about = "Apply the record's migrations and grants."
    owner = the_owner("sds-migrate-record", about, argv, given)
    if owner is None:
        return REFUSES_TO_START
    engine = owner.open(owner.settings.value_of(RECORD_DATABASE))
    try:
        return _checked_and_applied(owner, engine, versions)
    finally:
        engine.dispose()


def _checked_and_applied(owner: Owner, engine: Engine, versions: Sequence[Path]) -> int:
    try:
        due = _check_is_due(engine, versions)
    except OperationalError as error:
        # Not swallowed: couldn't check, named by the error's type, since its message can hold
        # the database's address.
        LOG.error(
            "couldn't check: no connection to the record's database as its owner",
            error=type(error).__name__,
        )
        return COULDNT_CHECK
    except SQLAlchemyError as error:
        # Not swallowed: as above.
        LOG.error("couldn't check: the record can't be read", error=type(error).__name__)
        return COULDNT_CHECK
    if due:
        # The record is copied only while nothing is connected to it.
        engine.dispose()
        result = owner.check_on_a_copy(versions)
        if result.answer is not Answer.PASSED:
            LOG.error("no migration is applied: the check on a copy of the record isn't passed")
            return EXIT_CODES[result.answer]
    return _apply(engine, owner.settings.value_of(RECORD_ROLE), versions)


def _check_is_due(engine: Engine, versions: Sequence[Path]) -> bool:
    with engine.connect() as connection:
        stands = standing(connection, versions)
        return stands is not Standing.CURRENT and holds_entries(connection)


def _apply(engine: Engine, running_role: str, versions: Sequence[Path]) -> int:
    try:
        migrate(engine, versions)
        with engine.begin() as connection:
            let_read_and_add(connection, running_role)
    except Exception as error:
        # Not swallowed: failed, named by the error's type alone, since its text can hold what a
        # statement was given.
        LOG.error("the migrations or grants failed", error=type(error).__name__)
        return FAILED
    return _holds_no_more(engine, running_role)


def _holds_no_more(engine: Engine, running_role: str) -> int:
    try:
        with engine.connect() as connection:
            beyond = rights_beyond(connection, running_role)
    except SQLAlchemyError as error:
        # Not swallowed: couldn't check, named by the error's type, as above.
        LOG.error(
            "couldn't check: the running role's rights can't be read", error=type(error).__name__
        )
        return COULDNT_CHECK
    if beyond:
        LOG.error(
            "the running role holds rights it isn't meant to have: take each away, and run this"
            " again",
            role=running_role,
            rights=list(beyond),
        )
        return FAILED
    LOG.info("the record's migrations and grants are applied")
    return 0
