"""Which databases are copies of a record's database.

Three things hold it. A copy has a mark, which is a comment on the database itself: a database made
from a template doesn't get it, and neither does one made from a backup of what's inside. Nothing
else is connected to a copy. And a copy lets in no one but its owner, where a record in service lets
its running part read and add, so a record in service is refused even when it's idle and marked.
Whoever makes the copy leaves out what the running part was granted, then marks it.
"""

from sqlalchemy import Connection, Engine, text

from sds.record.errors import NotACopyError
from sds.record.table import SCHEMA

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
COMMENT = text(
    "SELECT shobj_description(oid, 'pg_database') FROM pg_database "
    "WHERE datname = current_database()"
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
