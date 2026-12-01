"""The record's tables, as the migrations leave them. A test holds the two to each other."""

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
# Entries about a member that aren't tied to one piece of work. The member is named by its client's
# name and its own. A kind is a value of `kind` with what it holds in `body`, so adding a kind
# rewrites no row.
MEMBER_ENTRIES = Table(
    "member_entries",
    METADATA,
    Column("client", Text, nullable=False),
    Column("member", Text, nullable=False),
    Column("number", BigInteger, FetchedValue(), nullable=False, autoincrement=False),
    Column("kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("by_kind", Text, nullable=False),
    Column("by_name", Text, nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("zone", Text, nullable=False),
    Column("body", JSON, nullable=False),
    PrimaryKeyConstraint("client", "member", "number", name="member_entries_in_order"),
    UniqueConstraint("client", "member", "kind", "name", name="member_entries_by_key"),
)
