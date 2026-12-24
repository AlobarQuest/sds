"""The record, on PostgreSQL. `add` on either record is the one path that adds an entry.
`add_within` is that path for an entry about a work, in a transaction that's already open."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager, nullcontext
from itertools import groupby
from typing import Any

from sqlalchemy import (
    Connection,
    Engine,
    Function,
    Row,
    Table,
    func,
    insert,
    literal_column,
    select,
)
from sqlalchemy.exc import DBAPIError, OperationalError, SQLAlchemyError

from sds.orchestrator.entries import (
    Cancelled,
    Entry,
    Replied,
    Retried,
    Stuck,
    is_repeat,
)
from sds.record.cancelled_check import refusal_of_cancelled
from sds.record.errors import (
    NotAddedError,
    RefusedCancelledError,
    RefusedOnboardingError,
    RefusedReplyError,
    RefusedRetriedError,
    RefusedStuckError,
    UnreadableEntryError,
)
from sds.record.last_entries import LastEntry, last_entries
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_entries import is_repeat as is_repeat_about_member
from sds.record.onboarding_approval import refusal_of_onboarding
from sds.record.reply_check import refusal_of
from sds.record.retried_check import refusal_of_retried
from sds.record.rows import MEMBER_ROWS, WORK_ROWS, Rows
from sds.record.secret_screen import screen
from sds.record.stuck_check import refusal_of_stuck
from sds.record.table import ENTRIES, MEMBER_ENTRIES, SCHEMA
from sds.record.work_list import OPENINGS, Gist, UnreadWork, read_each


class PostgresRecord:
    """Meets `sds.orchestrator.record.Record`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def entries(self, work: str) -> tuple[Entry, ...]:
        with self._engine.connect() as connection:
            return entries_of(connection, work)

    def add(self, entry: Entry) -> None:
        _add_about_work(self._engine.begin, entry)


def add_within(connection: Connection, entry: Entry) -> bool:
    """Adds the entry in `connection`'s own transaction, which whoever opened it ends. Whether it
    was added: False for one the record already holds."""
    return _add_about_work(lambda: nullcontext(connection), entry)


def _add_about_work(begin: Callable[[], AbstractContextManager[Connection]], entry: Entry) -> bool:
    def check(connection: Connection) -> bool:
        kept = entries_of(connection, entry.work)
        if is_repeat(kept, entry):
            return False
        if isinstance(entry, Replied):
            _check_reply(kept, entry)
        if isinstance(entry, Stuck):
            _check_stuck(kept, entry)
        if isinstance(entry, Retried):
            _check_retried(kept, entry)
        if isinstance(entry, Cancelled):
            _check_cancelled(kept, entry)
        return True

    return _add(begin, WORK_ROWS, ENTRIES, entry, lambda: lock_on(entry.work), check)


class PostgresWorkList:
    """Meets `sds.record.work_list.WorkList`. It only reads."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def works(self) -> tuple[str, ...]:
        with self._engine.connect() as connection:
            return tuple(last_entries(connection))

    def entries(self, work: str) -> tuple[Entry, ...]:
        with self._engine.connect() as connection:
            return entries_of(connection, work)

    def opening(self, work: str) -> Entry | None:
        kinds = [kind.__name__ for kind in OPENINGS]
        rows = select(ENTRIES).where(ENTRIES.c.work == work, ENTRIES.c.kind.in_(kinds))
        with self._engine.connect() as connection:
            found = [WORK_ROWS.entry_of(row._asdict()) for row in connection.execute(rows)]
        return found[0] if len(found) == 1 else None

    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> dict[str, T | UnreadWork]:
        return read_each(self, gist, named)


class PostgresMemberRecord:
    """Meets `sds.record.member_record.MemberRecord`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def entries(self, member: MemberName) -> tuple[MemberEntry, ...]:
        with self._engine.connect() as connection:
            return member_entries_of(connection, member)

    def add(self, entry: MemberEntry) -> None:
        def check(connection: Connection) -> bool:
            kept = member_entries_of(connection, entry.member)
            if is_repeat_about_member(kept, entry):
                return False
            refusal = refusal_of_onboarding(kept, entry)
            if refusal is not None:
                raise RefusedOnboardingError(f"{MEMBER_ROWS.about(entry)}, is refused: {refusal}")
            return True

        _add(
            self._engine.begin,
            MEMBER_ROWS,
            MEMBER_ENTRIES,
            entry,
            lambda: lock_on_member(entry.member),
            check,
        )


class PostgresMemberList:
    """Meets `sds.record.member_record.MemberList`. It only reads."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def members(self, client: str) -> tuple[MemberName, ...]:
        names = (
            select(MEMBER_ENTRIES.c.member)
            .where(MEMBER_ENTRIES.c.client == client)
            .distinct()
            .order_by(MEMBER_ENTRIES.c.member)
        )
        with self._engine.connect() as connection:
            found = connection.execute(names).scalars()
            return tuple(MemberName(client=client, name=name) for name in found)


def _add[E: Entry | MemberEntry](
    begin: Callable[[], AbstractContextManager[Connection]],
    rows: Rows[Any, E],
    table: Table,
    entry: E,
    lock: Callable[[], Function],
    check: Callable[[Connection], bool],
) -> bool:
    """Adds the entry, in the transaction `begin` gives, unless `check` gives False, for a repeat,
    and gives whether it did. `check` raises to refuse it."""
    rows.check_kind(entry)
    # Before the repeat and reply checks, so that no message repeats a secret, and before any
    # database work.
    screen(entry)
    try:
        with begin() as connection:
            # Everything after this sees every entry at the place that was added before it.
            connection.execute(select(lock()))
            new = check(connection)
            if new:
                connection.execute(insert(table).values(rows.row_of(entry)))
            return new
    except (SQLAlchemyError, UnicodeError) as error:
        # The database's own message can repeat the row.
        why = _why(error)
        raise NotAddedError(
            f"{rows.about(entry)}, isn't known to be added: {why}",
            no_answer=isinstance(error, OperationalError),
        ) from None


def lock_on(work: str) -> Function:
    return getattr(func, SCHEMA).lock_work(work)


def lock_on_member(member: MemberName) -> Function:
    return getattr(func, SCHEMA).lock_member(member.client, member.name)


def entries_of(connection: Connection, work: str) -> tuple[Entry, ...]:
    """Raises on an entry that can't be read whole, in place of leaving it out."""
    rows = select(ENTRIES).where(ENTRIES.c.work == work).order_by(ENTRIES.c.number)
    return _whole(connection.execute(rows))


def _whole(rows: Iterable[Row[Any]]) -> tuple[Entry, ...]:
    """Each row's entry. Raises for the first that can't be read, with those that can."""
    entries: list[Entry] = []
    unread: UnreadableEntryError | None = None
    for row in rows:
        try:
            entries.append(WORK_ROWS.entry_of(row._asdict()))
        except UnreadableEntryError as error:
            # Not swallowed: raised below, once every other row is read.
            unread = unread or error
    if unread is not None:
        unread.readable = tuple(entries)
        raise unread
    return tuple(entries)


type ReadToItsLast = tuple[LastEntry, tuple[Entry, ...]]


def entries_of_each(
    connection: Connection, works: Iterable[str]
) -> dict[str, ReadToItsLast | UnreadableEntryError]:
    """The entries of each of `works`, as `entries_of` gives them, with which one is its last; or
    what one that can't be read raised. A work the record holds no entry about isn't given."""
    rows = (
        select(ENTRIES, literal_column("xmin::text").label("added_by"))
        .where(ENTRIES.c.work == func.any(list(works)))
        .order_by(ENTRIES.c.work, ENTRIES.c.number)
    )
    found: dict[str, ReadToItsLast | UnreadableEntryError] = {}
    for work, grouped in groupby(connection.execute(rows), key=lambda row: row.work):
        its = list(grouped)
        try:
            entries = _whole(its)
        except UnreadableEntryError as error:
            # Not swallowed: given to the caller, in place of the work's entries.
            found[work] = error
        else:
            found[work] = LastEntry(its[-1].number, its[-1].added_by), entries
    return found


def member_entries_of(connection: Connection, member: MemberName) -> tuple[MemberEntry, ...]:
    """Raises on an entry that can't be read whole, in place of leaving it out."""
    rows = (
        select(MEMBER_ENTRIES)
        .where(MEMBER_ENTRIES.c.client == member.client, MEMBER_ENTRIES.c.member == member.name)
        .order_by(MEMBER_ENTRIES.c.number)
    )
    return tuple(MEMBER_ROWS.entry_of(row._asdict()) for row in connection.execute(rows))


def _check_reply(kept: tuple[Entry, ...], entry: Replied) -> None:
    refusal = refusal_of(kept, entry)
    if refusal is not None:
        raise RefusedReplyError(f"{WORK_ROWS.about(entry)}, is refused: {refusal}")


def _check_stuck(kept: tuple[Entry, ...], entry: Stuck) -> None:
    refusal = refusal_of_stuck(kept, entry)
    if refusal is not None:
        raise RefusedStuckError(f"{WORK_ROWS.about(entry)}, is refused: {refusal}")


def _check_retried(kept: tuple[Entry, ...], entry: Retried) -> None:
    refusal = refusal_of_retried(kept, entry)
    if refusal is not None:
        raise RefusedRetriedError(f"{WORK_ROWS.about(entry)}, is refused: {refusal}")


def _check_cancelled(kept: tuple[Entry, ...], entry: Cancelled) -> None:
    refusal = refusal_of_cancelled(kept, entry)
    if refusal is not None:
        raise RefusedCancelledError(f"{WORK_ROWS.about(entry)}, is refused: {refusal}")


def _why(error: Exception) -> str:
    if not isinstance(error, DBAPIError):
        return type(error).__name__
    state = getattr(error.orig, "sqlstate", None) or "no state"
    constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    return f"{type(error).__name__}, {state}" + (f", {constraint}" if constraint else "")
