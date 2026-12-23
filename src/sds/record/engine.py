"""Open the record's database. This is the only place an engine is made.

Every wait on the database has a limit (rule 21). Connecting stops at one, for each address the host
has. A statement stops at another, which the server keeps, a wait for a lock included; and a server
that has gone silent, so can't keep it, is given up on `SILENT_FOR` seconds later, and its
connection closed. The server asks after a client that has gone silent too, and ends its session, so
no lock it held is kept for long.
"""

from collections.abc import Callable
from typing import Any, Final

import psycopg
from psycopg.pq import TransactionStatus
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from sds.record.errors import BadAddressError

# A session in UTC gives back each time with a fixed offset. The zone is kept beside the time.
UTC_SESSION = "-c TimeZone=UTC"
# The server asks after a client it hasn't heard from for 30 seconds, and ends its session after
# three asks, 10 seconds apart, with no answer.
CLIENT_GONE = "-c tcp_keepalives_idle=30 -c tcp_keepalives_interval=10 -c tcp_keepalives_count=3"

# The seconds each may take where no setting says. `sds.instance.outside_settings` holds the
# instance's two settings.
DEFAULT_CONNECT_LIMIT: Final = 10
DEFAULT_STATEMENT_LIMIT: Final = 30
# The seconds one statement of a migration may take: it can rewrite a whole table.
MIGRATION_STATEMENT_LIMIT: Final = 1800
# The seconds past a statement's limit before a server that hasn't answered is silent.
SILENT_FOR: Final = 5


def open_engine(
    address: str,
    *,
    connect_limit: int = DEFAULT_CONNECT_LIMIT,
    statement_limit: int = DEFAULT_STATEMENT_LIMIT,
) -> Engine:
    """The address can hold a password, so it's in no message, and neither is what a row holds.
    Each limit is in seconds."""
    try:
        url = make_url(address)
        name = url.get_backend_name()
    except (ArgumentError, ValueError):
        # The library's own message can hold a part of the address.
        raise BadAddressError("the database's address can't be read") from None
    if name != "postgresql":
        raise BadAddressError("the database's address doesn't start with postgresql://")
    engine = create_engine(
        url.set(drivername="postgresql+psycopg"),
        hide_parameters=True,
        # `add` takes a lock and then reads what was there before it, so it needs a fresh read.
        isolation_level="READ COMMITTED",
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": connect_limit,
            "options": f"{UTC_SESSION} {CLIENT_GONE} -c statement_timeout={statement_limit}s",
        },
    )

    # First, so SQLAlchemy's own statements on a new connection are limited too.
    @event.listens_for(engine, "connect", insert=True)
    def _limited(connection: psycopg.Connection, _record: object) -> None:
        connection.wait = _wait_at_most(statement_limit + SILENT_FOR, connection)

    return engine


def _wait_at_most(limit: float, connection: psycopg.Connection) -> Callable[..., Any]:
    """`connection`'s own wait for the server's answer, which every statement makes, given up on
    after `limit` seconds."""
    wait = connection.wait

    def limited(answer: Any, *given: Any, **options: Any) -> Any:
        try:
            return wait(answer, *given, **{"timeout": limit, **options})
        except psycopg.OperationalError:
            # With its statement unanswered the connection can't be used again. Closed, it's
            # one SQLAlchemy replaces.
            if connection.info.transaction_status is TransactionStatus.ACTIVE:
                connection.close()
            raise

    return limited
