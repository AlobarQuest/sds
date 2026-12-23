"""Check the migrations on a copy of a record: every entry is still there, and unchanged.

Every entry is each entry about a work, then each entry about a member.

`check_on_a_copy` makes the copy itself, checks it, and drops it, and never writes to the record.
`check_migrations` checks a copy that's there already.
"""

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from sqlalchemy import Connection, Engine, select
from sqlalchemy.exc import SQLAlchemyError

from sds.checks.result import Answer, Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.orchestrator.entries import Entry
from sds.record.copies import a_copy, check_is_a_copy, hold, holds_entries
from sds.record.engine import MIGRATION_STATEMENT_LIMIT, open_engine
from sds.record.errors import RecordError, UnreadableEntryError
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.migrate import (
    VERSIONS,
    Standing,
    applied_to,
    are_applied,
    migrate_on,
    standing,
)
from sds.record.postgres_record import entries_of, member_entries_of
from sds.record.rows import is_same_entry, rows_for
from sds.record.table import ENTRIES, MEMBER_ENTRIES

CHECK: Final = "the migrations keep the record"
Reader = Callable[[Connection], tuple[Entry | MemberEntry, ...]]


def every_entry(connection: Connection) -> tuple[Entry | MemberEntry, ...]:
    """Raises when either table is missing: a table that's gone isn't a table with no entries."""
    return every_work_entry(connection) + _every_member_entry(connection)


def every_work_entry(connection: Connection) -> tuple[Entry, ...]:
    """How a record from before entries about a member is read."""
    works = select(ENTRIES.c.work).distinct().order_by(ENTRIES.c.work)
    found = connection.execute(works).scalars().all()
    return tuple(entry for work in found for entry in entries_of(connection, work))


def _every_member_entry(connection: Connection) -> tuple[MemberEntry, ...]:
    columns = (MEMBER_ENTRIES.c.client, MEMBER_ENTRIES.c.member)
    members = select(*columns).distinct().order_by(*columns)
    found = [MemberName(client, name) for client, name in connection.execute(members)]
    return tuple(entry for member in found for entry in member_entries_of(connection, member))


# How a record is read before the migrations, by the last one applied to it, where that isn't
# `every_entry`: the baseline has no table of entries about a member.
READ_BEFORE: Final[dict[str, Reader]] = {"0001_baseline": every_work_entry}


def check_on_a_copy(
    open_database: Callable[[str], Engine], record: str, versions: Sequence[Path] = (VERSIONS,)
) -> Result:
    """`record` is the name of the record's database, and `open_database` opens a database of its
    server by name, as the record's owner. A copy that couldn't be dropped is never passed."""
    found: list[Result] = []

    def check() -> Found:
        try:
            read = _reader_of_the_record(open_database, record, versions)
            with a_copy(open_database, record) as copy:
                found.append(run_check(CHECK, lambda: _check(copy, versions, read, every_entry)))
        except SQLAlchemyError as error:
            raise CouldntCheckError(f"the record can't be read: {type(error).__name__}") from None
        except RecordError as error:
            raise CouldntCheckError(str(error)) from None
        return Found(1, "copy")

    made = run_check(CHECK, check)
    if not found:
        return made
    [result] = found
    if made.answer is Answer.PASSED:
        return result
    answer = Answer.COULDNT_CHECK if result.answer is Answer.PASSED else result.answer
    reason = "; ".join(each for each in (result.reason, made.reason) if each)
    return Result(CHECK, answer, reason, result.examined)


def _reader_of_the_record(
    open_database: Callable[[str], Engine], record: str, versions: Sequence[Path]
) -> Reader:
    """How the record is read as it stands, once there's something to check. Its connection is
    closed after, since nothing may be connected to a record that's copied."""
    engine = open_database(record)
    try:
        with engine.connect() as connection:
            stands = standing(connection, versions)
            if stands is Standing.CURRENT:
                raise CouldntCheckError("there's no migration to apply to this record")
            if stands is not Standing.BEHIND:
                raise CouldntCheckError(f"this release can't migrate the record: {stands.value}")
            if not holds_entries(connection):
                raise CouldntCheckError("the record holds no entry, so there's nothing to check")
            [applied] = applied_to(connection) or ("",)
            return READ_BEFORE.get(applied, every_entry)
    finally:
        engine.dispose()


def check_migrations(
    copy: str,
    versions: Sequence[Path] = (VERSIONS,),
    *,
    read_before: Reader = every_entry,
    read_after: Reader = every_entry,
) -> Result:
    """`copy` is the address of the copy, which the migrations change.

    A release that stores entries another way gives the way it read them before as `read_before`.
    A copy from before entries about a member is read with `every_work_entry`: `every_entry` finds
    no table of them there and gives couldn't check, since a missing table isn't an empty one.
    """
    return run_check(
        CHECK,
        lambda: _check(
            open_engine(copy, statement_limit=MIGRATION_STATEMENT_LIMIT),
            versions,
            read_before,
            read_after,
        ),
    )


def _check(
    engine: Engine, versions: Sequence[Path], read_before: Reader, read_after: Reader
) -> Found:
    try:
        with engine.begin() as connection:
            before = _before(connection, versions, read_before)
            _migrate(connection, versions)
        return _compare(before, engine, read_after)
    except SQLAlchemyError as error:
        # The database's own message can repeat a row.
        raise CouldntCheckError(f"the copy can't be read: {type(error).__name__}") from None
    finally:
        engine.dispose()


def _before(
    connection: Connection, versions: Sequence[Path], read: Reader
) -> tuple[Entry | MemberEntry, ...]:
    try:
        check_is_a_copy(connection)
        if are_applied(connection, versions):
            raise CouldntCheckError("there's no migration to apply to this copy")
        hold(connection)
        return read(connection)
    except RecordError as error:
        raise CouldntCheckError(str(error)) from None


def _migrate(connection: Connection, versions: Sequence[Path]) -> None:
    try:
        migrate_on(connection, versions)
    except Exception as error:
        raise CouldntCheckError(f"the migrations raised {type(error).__name__}") from None


def _compare(before: tuple[Entry | MemberEntry, ...], engine: Engine, read: Reader) -> Found:
    with engine.connect() as connection:
        try:
            after = read(connection)
        except UnreadableEntryError as error:
            return Found(len(before), "entries", (f"after the migrations, {error}",))
    return Found(len(before), "entries", _differences(before, after))


def _differences(
    before: tuple[Entry | MemberEntry, ...], after: tuple[Entry | MemberEntry, ...]
) -> tuple[str, ...]:
    """Every place counts, so a lost entry also shows as a difference in those after it."""
    problems = [
        f"{rows_for(was).about(was)}, isn't what is there after the migrations"
        for was, is_now in zip(before, after, strict=False)
        if not is_same_entry(was, is_now)
    ]
    if len(before) != len(after):
        problems.append(f"{len(before)} entries became {len(after)}")
    return tuple(problems)
