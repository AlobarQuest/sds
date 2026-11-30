"""What the running part of an instance may do to the record: read it, and add to it."""

from sqlalchemy import Connection, text

from sds.record.table import METADATA, SCHEMA


def let_read_and_add(connection: Connection, role: str) -> None:
    """Run by the record's owner, after the migrations. The role's name is the instance's."""
    quote = connection.dialect.identifier_preparer
    to_role = f"TO {quote.quote_identifier(role)}"
    connection.execute(text(f"GRANT USAGE ON SCHEMA {SCHEMA} {to_role}"))
    for table in METADATA.sorted_tables:
        name = quote.format_table(table)
        connection.execute(text(f"GRANT SELECT, INSERT ON {name} {to_role}"))
