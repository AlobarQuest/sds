"""Which databases are copies of a record's database.

Three things hold it. A copy has a mark, which is a comment on the database itself: a database made
from a template doesn't get it, and neither does one made from a backup of what's inside. Nothing
else is connected to a copy. And a copy lets in no one but its owner, where a record in service lets
its running part read and add, so a record in service is refused even when it's idle and marked.
Whoever makes the copy leaves out what the running part was granted, then marks it.

`a_copy` makes one, as the record's owner, and drops it. It's a database beside the record's, made
from it whole, so it holds each table, trigger, and row the record does. PostgreSQL makes one only
while nothing is connected to the record, and only for a role that may create a database. A record's
copy always has one name, `copy_name`'s, which no other database has, so one that a stopped run left
is dropped before the next is made. Nothing here writes to the record.
"""

import hashlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Final

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import DBAPIError

from sds.record.errors import CopyLeftError, NoCopyError, NotACopyError
from sds.record.table import SCHEMA

COPY: Final = "sds_migration_copy_"
# The database every PostgreSQL server has. A database is made and dropped from another one.
BESIDE: Final = "postgres"
WHY_NO_COPY: Final = {
    "42501": "the owner's role may not create a database",
    "55006": "something is connected to the record's database",
}
MARK = "a copy of a record, for trying migrations on"
OTHERS = text(
    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
    "AND usename IS NOT NULL AND pid <> pg_backend_pid()"
)
LET_IN = text(
    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    "CROSS JOIN LATERAL aclexplode(c.relacl) a "
    f"WHERE n.nspname = '{SCHEMA}' AND a.grantee <> c.relowner"
)
TABLES = text(
    "SELECT c.oid::regclass::text FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    f"WHERE n.nspname = '{SCHEMA}' AND c.relkind IN ('r', 'p')"
)
GRANTED = text(
    "SELECT DISTINCT CASE a.grantee WHEN 0 THEN 'PUBLIC' "
    "ELSE quote_ident(pg_get_userbyid(a.grantee)) END "
    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    "CROSS JOIN LATERAL aclexplode(c.relacl) a "
    f"WHERE n.nspname = '{SCHEMA}' AND a.grantee <> c.relowner"
)
COMMENT = text(
    "SELECT shobj_description(oid, 'pg_database') FROM pg_database "
    "WHERE datname = current_database()"
)


@contextmanager
def a_copy(open_database: Callable[[str], Engine], record: str) -> Iterator[Engine]:
    """The copy of the database named `record`, marked, and dropped at the end whatever happens.

    `open_database` opens a database of the record's server by its name, as the record's owner.
    Raises `NoCopyError` when it can't be made, and `CopyLeftError` when it can't be dropped.
    """
    name = copy_name(record)
    beside = open_database(BESIDE)
    try:
        _drop(beside, name)
        _run(beside, f"CREATE DATABASE {_quoted(beside, name)} TEMPLATE {_quoted(beside, record)}")
        copy = open_database(name)
        try:
            _take_back_grants(copy)
            mark_as_copy(copy)
            # Nothing else may be connected to a copy, this pool's own connection included.
            copy.dispose()
            yield copy
        finally:
            copy.dispose()
            try:
                _drop(beside, name)
            except DBAPIError as error:
                raise CopyLeftError(f"the copy, {name}, isn't dropped: {_why(error)}") from None
    except DBAPIError as error:
        # The database's own message can hold what a statement was given.
        raise NoCopyError(f"the record couldn't be copied: {_why(error)}") from None
    finally:
        beside.dispose()


def copy_name(record: str) -> str:
    """The same length whatever the record's is, since PostgreSQL cuts a long name short, and it
    could then be another database's."""
    return f"{COPY}{hashlib.sha256(record.encode()).hexdigest()[:16]}"


def _drop(beside: Engine, name: str) -> None:
    _run(beside, f"DROP DATABASE IF EXISTS {_quoted(beside, name)} WITH (FORCE)")


def _run(engine: Engine, statement: str) -> None:
    """Outside a transaction, which is the only place a database is made or dropped."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql(statement)


def _quoted(engine: Engine, name: str) -> str:
    return engine.dialect.identifier_preparer.quote_identifier(name)


def _take_back_grants(copy: Engine) -> None:
    with copy.begin() as connection:
        for role in connection.execute(GRANTED).scalars().all():
            connection.exec_driver_sql(f"REVOKE ALL ON ALL TABLES IN SCHEMA {SCHEMA} FROM {role}")


def _why(error: DBAPIError) -> str:
    state = getattr(error.orig, "sqlstate", None) or "no state"
    return WHY_NO_COPY.get(state, f"{type(error).__name__}, {state}")


def holds_entries(connection: Connection) -> bool:
    """Whether any table of the record's holds a row. A record with no table yet holds none."""
    return any(
        connection.execute(text(f"SELECT EXISTS (SELECT FROM {table})")).scalar_one()
        for table in connection.execute(TABLES).scalars().all()
    )


def mark_as_copy(engine: Engine) -> None:
    with engine.begin() as connection:
        _check_not_in_service(connection)
        name = connection.execute(text("SELECT quote_ident(current_database())")).scalar_one()
        connection.execute(text(f"COMMENT ON DATABASE {name} IS '{MARK}'"))


def check_is_a_copy(connection: Connection) -> None:
    if connection.execute(COMMENT).scalar_one() != MARK:
        raise NotACopyError("the database isn't marked as a copy")
    _check_not_in_service(connection)


def hold(connection: Connection) -> None:
    """Until the connection's act ends, nothing else adds. It doesn't wait for what already does."""
    for table in connection.execute(TABLES).scalars().all():
        connection.execute(text(f"LOCK TABLE {table} IN EXCLUSIVE MODE NOWAIT"))


def _check_not_in_service(connection: Connection) -> None:
    if connection.execute(LET_IN).scalar_one() != 0:
        raise NotACopyError("a role that isn't the owner is let in, so the record is in service")
    if connection.execute(OTHERS).scalar_one() != 0:
        raise NotACopyError("the database is in use, so it isn't a copy to try migrations on")
