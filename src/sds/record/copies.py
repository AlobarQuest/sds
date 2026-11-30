"""Which databases are copies of a record's database.

The mark is a comment on the database itself. PostgreSQL doesn't give it to a copy made from a
template, and a backup of what's inside the database doesn't hold it. So a record's own database
never gets it from anywhere: it's put on each copy, by whoever made the copy.
"""

from sqlalchemy import Connection, Engine, text

from sds.record.errors import NotACopyError

MARK = "a copy of a record, for trying migrations on"
OTHERS = text(
    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
    "AND usename IS NOT NULL AND pid <> pg_backend_pid()"
)
COMMENT = text(
    "SELECT shobj_description(oid, 'pg_database') FROM pg_database "
    "WHERE datname = current_database()"
)


def mark_as_copy(engine: Engine) -> None:
    """A database that anything else is connected to isn't a copy for this: it's in use."""
    with engine.begin() as connection:
        _check_not_in_use(connection)
        name = connection.execute(text("SELECT quote_ident(current_database())")).scalar_one()
        connection.execute(text(f"COMMENT ON DATABASE {name} IS '{MARK}'"))


def check_is_a_copy(connection: Connection) -> None:
    if connection.execute(COMMENT).scalar_one() != MARK:
        raise NotACopyError("the database isn't marked as a copy")
    _check_not_in_use(connection)


def _check_not_in_use(connection: Connection) -> None:
    if connection.execute(OTHERS).scalar_one() != 0:
        raise NotACopyError("the database is in use, so it isn't a copy to try migrations on")
