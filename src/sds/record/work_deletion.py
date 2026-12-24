"""Deleting one work's rows, the Warden's separate way (rule 28). No operational part of SDS imports
this; `sds.record.delete_work`, the command the Warden runs, is its one caller.

`shown` reads what the record holds of a work, for the command to say before it deletes (rule 25).
`delete_shown` deletes exactly those rows in one transaction, as the record's owner, with the guard,
`record.refuse_change`, turned off on `record.entries` for that transaction alone, and back on,
always, before it ends. Then, with the guard on, that transaction adds one entry saying that the
Warden deleted a work, when, and how many entries (`sds.record.works_deleted`), through the record's
one path. It undoes the whole transaction, deleting nothing and adding nothing, when the work is
held, when the rows aren't the ones shown, when the guard doesn't refuse a change again, or when the
entry can't be added; and after it commits, it checks the guard again.

A held work's rows are what keeps SDS from trying its change again (rule 36), so they stay until the
Warden lifts the hold: a `Held` whose round has no `Lifted`, whatever became of the work since. It's
read once the transaction holds the lock, so a hold added after the rows were shown refuses too.

Entries about a member are never touched: their table's guard stays on throughout.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Final, NoReturn

from sqlalchemy import Connection, Engine, delete, func, select, text
from sqlalchemy.exc import DBAPIError, OperationalError, SQLAlchemyError

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Held, Lifted
from sds.orchestrator.stages import Stage
from sds.record.errors import NotAddedError, UnreadableEntryError
from sds.record.postgres_record import add_within
from sds.record.rows import WORK_ROWS
from sds.record.table import ENTRIES
from sds.record.works_deleted import WorkDeleted, works_deleted_work

THE_WARDEN: Final = Actor(ActorKind.WARDEN, "the Warden")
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
    """Undoes the transaction; `deletion` is its answer."""

    def __init__(self, deletion: Deletion) -> None:
        super().__init__(deletion.reason)
        self.deletion = deletion


HELD: Final = "the work is held, so nothing is deleted until you lift its hold"
HOLD_UNREAD: Final = "whether the work is held can't be read, so nothing is deleted"
CHANGED: Final = "the work's rows changed after they were shown"
NOT_REFUSING: Final = "the guard doesn't refuse a change again, so nothing is deleted"
NOT_SAID: Final = "the deletion's entry wasn't added, so nothing is deleted"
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


def delete_shown(
    engine: Engine,
    held: Shown,
    client: str,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Deletion:
    """Deletes the rows `held` names, and only those, as `engine`'s role, which owns the record, and
    adds the entry that says so. `client` is whose record it is."""
    try:
        with engine.begin() as connection:
            connection.execute(text("LOCK TABLE record.entries IN ACCESS EXCLUSIVE MODE"))
            if _is_held(connection, held.work):
                raise _UndoneError(Deletion(Deleted.FAILED, HELD))
            if shown(connection, held.work) != held:
                raise _UndoneError(Deletion(Deleted.FAILED, CHANGED))
            connection.execute(text(GUARD_OFF))
            entries = _delete_rows(connection, held.work)
            connection.execute(text(GUARD_ON))
            if not guard_refuses(connection):
                raise _UndoneError(Deletion(Deleted.FAILED, NOT_REFUSING))
            if not add_within(connection, _said(client, entries, now())):
                raise _UndoneError(Deletion(Deleted.FAILED, NOT_SAID))
    except _UndoneError as undone:
        # Not swallowed: the transaction is undone, and what undid it is the answer.
        return undone.deletion
    except OperationalError as error:
        # Not swallowed: a transaction the database ended is couldn't check.
        return Deletion(Deleted.COULDNT_CHECK, NO_CONNECTION, type(error).__name__)
    except Exception as error:
        # Not swallowed: as above when the database ended it as the entry was added; and else a step
        # that fails undoes the transaction, and is named by its type alone.
        if isinstance(error, NotAddedError) and error.no_answer:
            return Deletion(Deleted.COULDNT_CHECK, NO_CONNECTION, type(error).__name__)
        return Deletion(Deleted.FAILED, STEP_FAILED, type(error).__name__)
    return _checked_after(engine)


def _is_held(connection: Connection, work: str) -> bool:
    """Whether a round of the work is held and its hold isn't lifted. Only the entries that say so
    are read, so any other that can't be read keeps no one from deleting the work."""
    kinds = [kind.__name__ for kind in (Held, Lifted)]
    rows = select(ENTRIES).where(ENTRIES.c.work == work, ENTRIES.c.kind.in_(kinds))
    try:
        entries = [WORK_ROWS.entry_of(row._asdict()) for row in connection.execute(rows)]
    except OperationalError:
        raise
    except (SQLAlchemyError, UnreadableEntryError) as error:
        # Not swallowed: undoes the transaction as couldn't check, named by the error's type.
        unread = Deletion(Deleted.COULDNT_CHECK, HOLD_UNREAD, type(error).__name__)
        raise _UndoneError(unread) from None
    lifted = {entry.round for entry in entries if isinstance(entry, Lifted)}
    return any(isinstance(entry, Held) and entry.round not in lifted for entry in entries)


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


def _delete_rows(connection: Connection, work: str) -> int:
    """How many it deleted."""
    return connection.execute(delete(ENTRIES).where(ENTRIES.c.work == work)).rowcount


def _said(client: str, entries: int, at: datetime) -> WorkDeleted:
    """It names nothing of the work, its id included, since an id can hold content."""
    return WorkDeleted(
        work=works_deleted_work(client),
        stage=Stage.INTAKE,
        round=1,
        by=THE_WARDEN,
        at=at,
        deleted_at=at,
        entries=entries,
    )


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
