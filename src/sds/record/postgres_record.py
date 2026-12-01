"""The record, on PostgreSQL. `add` is the one path that adds an entry."""

from sqlalchemy import Connection, Engine, Function, func, insert, select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from sds.orchestrator.entries import Entry, Replied, is_repeat
from sds.record.errors import NotAddedError, RefusedReplyError
from sds.record.reply_check import refusal_of
from sds.record.rows import about, check_kind, entry_of, row_of
from sds.record.secret_screen import screen
from sds.record.table import ENTRIES, SCHEMA


class PostgresRecord:
    """Meets `sds.orchestrator.record.Record`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def entries(self, work: str) -> tuple[Entry, ...]:
        with self._engine.connect() as connection:
            return entries_of(connection, work)

    def add(self, entry: Entry) -> None:
        check_kind(entry)
        # Before the repeat and reply checks, so that no message repeats a secret, and before any
        # database work.
        screen(entry)
        try:
            with self._engine.begin() as connection:
                # Everything after this sees every entry about the work that was added before it.
                connection.execute(select(lock_on(entry.work)))
                kept = entries_of(connection, entry.work)
                if is_repeat(kept, entry):
                    return
                if isinstance(entry, Replied):
                    _check_reply(kept, entry)
                connection.execute(insert(ENTRIES).values(row_of(entry)))
        except (SQLAlchemyError, UnicodeError) as error:
            # The database's own message can repeat the row.
            raise NotAddedError(f"{about(entry)}, isn't known to be added: {_why(error)}") from None


def lock_on(work: str) -> Function:
    return getattr(func, SCHEMA).lock_work(work)


def entries_of(connection: Connection, work: str) -> tuple[Entry, ...]:
    """Raises on an entry that can't be read whole, in place of leaving it out."""
    rows = select(ENTRIES).where(ENTRIES.c.work == work).order_by(ENTRIES.c.number)
    return tuple(entry_of(row._asdict()) for row in connection.execute(rows))


def _check_reply(kept: tuple[Entry, ...], entry: Replied) -> None:
    refusal = refusal_of(kept, entry)
    if refusal is not None:
        raise RefusedReplyError(f"{about(entry)}, is refused: {refusal}")


def _why(error: Exception) -> str:
    if not isinstance(error, DBAPIError):
        return type(error).__name__
    state = getattr(error.orig, "sqlstate", None) or "no state"
    constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    return f"{type(error).__name__}, {state}" + (f", {constraint}" if constraint else "")
