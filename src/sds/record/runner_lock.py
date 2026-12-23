"""The lock that lets one runner act on a record (rule 21).

It's a PostgreSQL session advisory lock, on a connection of its own, so the server lets it go when
that connection ends, however the process ended. Its key is two whole numbers. The record's own
locks for a work and a member (`schema/versions/`) each take one, and PostgreSQL keeps the two forms
apart, so none can meet it. An advisory lock is the database's, so each record has one of its own.
"""

import threading
from typing import Final

import structlog
from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.exc import SQLAlchemyError

LOG = structlog.get_logger(__name__)

# "SDS" in ASCII, and the first of SDS's locks of this form.
KEY: Final = (0x534453, 1)


class RunnerLock:
    """`engine` opens the record's database. Any thread may ask whether the lock is held."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._one_at_a_time = threading.Lock()
        self._connection: Connection | None = None
        self._held = False

    def take(self) -> bool:
        """Whether this now holds the lock; False while another runner does. It doesn't wait for
        the lock. It raises when the database can't be asked."""
        with self._one_at_a_time:
            connection = self._connection or self._opened()
            self._connection = connection
            try:
                taken = connection.execute(select(func.pg_try_advisory_lock(*KEY)))
                self._held = taken.scalar_one()
            except BaseException:
                # Not swallowed: raised, once the connection is given up on.
                self._give_up_the_connection()
                raise
            return self._held

    def held(self) -> bool:
        """Whether the lock is still held, asked of the server on the lock's own connection. An
        answer that doesn't come is no: once lost, it's lost until it's taken again."""
        with self._one_at_a_time:
            if not self._held or self._connection is None:
                return False
            try:
                self._connection.execute(select(1))
            except SQLAlchemyError as error:
                # Not swallowed: logged by its type, and the answer is no.
                LOG.error("the runner's lock is lost", error=type(error).__name__)
                self._give_up_the_connection()
            return self._held

    def release(self) -> None:
        """Let the lock go, by ending its connection."""
        with self._one_at_a_time:
            self._give_up_the_connection()

    def _opened(self) -> Connection:
        connection = self._engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        # Out of the pool, so closing it ends the session, and the lock with it.
        connection.detach()
        return connection

    def _give_up_the_connection(self) -> None:
        connection, self._connection, self._held = self._connection, None, False
        if connection is None:
            return
        try:
            connection.close()
        except SQLAlchemyError as error:
            # Not swallowed: logged by its type. The connection is broken, so its session has ended
            # or the server ends it.
            LOG.warning("the runner's lock's connection didn't close", error=type(error).__name__)
