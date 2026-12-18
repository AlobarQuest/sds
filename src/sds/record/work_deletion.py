"""Deleting one work's rows, the Warden's separate way (rule 28). No operational part of SDS imports
this; `sds.record.delete_work`, the command the Warden runs, is its one caller.

`shown` reads what the record holds of a work, for the command to say before it deletes (rule 25).
`delete` deletes exactly those rows in one transaction, as the record's owner, with the guard,
`record.refuse_change`, turned off on `record.entries` for that transaction alone, and back on,
always, before it ends. It undoes the whole transaction, deleting nothing, when the rows aren't the
ones shown or when the guard doesn't refuse a change again; and after it commits, it checks the
guard again. Entries about a member are never touched: their table's guard stays on throughout.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sqlalchemy import Connection, Engine, delete, func, select, text
from sqlalchemy.exc import DBAPIError, OperationalError

from sds.record.table import ENTRIES

# PostgreSQL's code for `integrity_constraint_violation`, which the guard raises.
REFUSED: Final = "23000"
GUARD_OFF: Final = "ALTER TABLE record.entries DISABLE TRIGGER refuse_change"
# Always, as the baseline left it, so that a session can't pass over it.
GUARD_ON: Final = "ALTER TABLE record.entries ENABLE ALWAYS TRIGGER refuse_change"
GUARD_STATE: Final = (
    "SELECT t.tgenabled FROM pg_trigger t WHERE t.tgname = 'refuse_change' "
    "AND t.tgrelid = 'record.entries'::regclass"
)
# A change of no rows: the guard fires for each statement, so it refuses this one too.
A_CHANGE: Final = "DELETE FROM record.entries WHERE false"


@dataclass(frozen=True)
class Shown:
    """What the record holds of one work: its id, the kind and name of its first entry, and how
    many rows of each kind. The work's id is its first entry's name for a request."""

    work: str
    first_kind: str | None
    first_name: str | None
    kinds: dict[str, int]

    @property
    def rows(self) -> int:
        return sum(self.kinds.values())


class Deleted(Enum):
    PASSED = "passed"
    FAILED = "failed"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a deletion's answer is one of three; compare it with `is`")


@dataclass(frozen=True)
class Deletion:
    """The answer, why, and the type of the error that gave it, if one did: never its text, which
    can hold what a statement was given."""

    answer: Deleted
    reason: str
    error: str | None = None


class _UndoneError(Exception):
    """Undoes the transaction; `reason` says why."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


CHANGED: Final = "the work's rows changed after they were shown"
NOT_REFUSING: Final = "the guard doesn't refuse a change again, so nothing is deleted"
# A lost connection, a lock wait, or a shutdown: a commit cut off may or may not have ended, so
# running the command again tells.
NO_CONNECTION: Final = "the record's database ended the transaction; run the command again to see"
STEP_FAILED: Final = "a step failed, so nothing is deleted"
STILL_OFF: Final = "the rows are deleted, but the guard doesn't refuse a change"


def shown(connection: Connection, work: str) -> Shown:
    by_kind = select(ENTRIES.c.kind, func.count()).where(ENTRIES.c.work == work)
    counted = connection.execute(by_kind.group_by(ENTRIES.c.kind))
    kinds = {kind: count for kind, count in counted}
    first = connection.execute(
        select(ENTRIES.c.kind, ENTRIES.c.name)
        .where(ENTRIES.c.work == work)
        .order_by(ENTRIES.c.number)
        .limit(1)
    ).first()
    return Shown(work, *(first or (None, None)), kinds=kinds)


def delete_shown(engine: Engine, held: Shown) -> Deletion:
    """Deletes the rows `held` names, and only those, as `engine`'s role, which owns the record."""
    try:
        with engine.begin() as connection:
            connection.execute(text("LOCK TABLE record.entries IN ACCESS EXCLUSIVE MODE"))
            if shown(connection, held.work) != held:
                raise _UndoneError(CHANGED)
            connection.execute(text(GUARD_OFF))
            _delete_rows(connection, held.work)
            connection.execute(text(GUARD_ON))
            if not guard_refuses(connection):
                raise _UndoneError(NOT_REFUSING)
    except _UndoneError as undone:
        # Not swallowed: the transaction is undone, and its reason is the answer.
        return Deletion(Deleted.FAILED, undone.reason)
    except OperationalError as error:
        # Not swallowed: a transaction the database ended is couldn't check.
        return Deletion(Deleted.COULDNT_CHECK, NO_CONNECTION, type(error).__name__)
    except Exception as error:
        # Not swallowed: a step that fails undoes the transaction, and is named by its type alone.
        return Deletion(Deleted.FAILED, STEP_FAILED, type(error).__name__)
    return _checked_after(engine)


def guard_refuses(connection: Connection) -> bool:
    """Whether the guard is on, always, and refuses a change. The change is in a savepoint, which
    is undone."""
    if connection.execute(text(GUARD_STATE)).scalar_one_or_none() != "A":
        return False
    try:
        with connection.begin_nested():
            connection.execute(text(A_CHANGE))
    except DBAPIError as refused:
        # Not swallowed: the refusal is what's checked for, and its savepoint is undone.
        return getattr(refused.orig, "sqlstate", None) == REFUSED
    return False


def _delete_rows(connection: Connection, work: str) -> None:
    connection.execute(delete(ENTRIES).where(ENTRIES.c.work == work))


def _checked_after(engine: Engine) -> Deletion:
    try:
        with engine.begin() as connection:
            refuses = guard_refuses(connection)
    except OperationalError as error:
        # Not swallowed: the rows are deleted, and whether the guard refuses is couldn't check.
        reason = "the rows are deleted, but there's no connection to check the guard after"
        return Deletion(Deleted.COULDNT_CHECK, reason, type(error).__name__)
    if not refuses:
        return Deletion(Deleted.FAILED, STILL_OFF)
    return Deletion(Deleted.PASSED, "the work's rows are deleted, and the guard refuses again")
