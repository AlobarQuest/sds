"""What the running part of an instance may do to the record: read it, and add to it.

It may also read Alembic's version table, which says which migrations are applied, so that it can
answer whether it's ready. It can't change that table.
"""

from sqlalchemy import Connection, text

from sds.record.table import METADATA, SCHEMA


def let_read_and_add(connection: Connection, role: str) -> None:
    """Run by the record's owner after each migration. The role's name is the instance's."""
    quote = connection.dialect.identifier_preparer
    to_role = f"TO {quote.quote_identifier(role)}"
    connection.execute(text(f"GRANT USAGE ON SCHEMA {SCHEMA} {to_role}"))
    for table in METADATA.sorted_tables:
        name = quote.format_table(table)
        connection.execute(text(f"GRANT SELECT, INSERT ON {name} {to_role}"))
    connection.execute(text(f"GRANT SELECT ON public.alembic_version {to_role}"))
