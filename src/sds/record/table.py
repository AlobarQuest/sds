"""The record's table, as the migrations leave it. A test holds the two to each other."""

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    FetchedValue,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

SCHEMA = "record"
METADATA = MetaData(schema=SCHEMA)
# Not `jsonb`, which refuses some text that Python holds, and so a reply that has it.
ENTRIES = Table(
    "entries",
    METADATA,
    Column("work", Text, nullable=False),
    Column("number", BigInteger, FetchedValue(), nullable=False, autoincrement=False),
    Column("kind", Text, nullable=False),
    Column("stage", Text, nullable=False),
    Column("round", BigInteger, nullable=False),
    Column("name", Text, nullable=False),
    Column("by_kind", Text, nullable=False),
    Column("by_name", Text, nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("zone", Text, nullable=False),
    Column("body", JSON, nullable=False),
    PrimaryKeyConstraint("work", "number", name="entries_in_order"),
    UniqueConstraint("work", "stage", "round", "kind", "name", name="entries_by_key"),
)
