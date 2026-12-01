"""Entries about a member that aren't tied to one piece of work, beside the entries about a work."""

from importlib import import_module
from typing import cast

import sqlalchemy as sa
from alembic.operations import Operations

revision = "0002_member_entries"
down_revision = "0001_baseline"

op = cast(Operations, import_module("alembic.op"))

# As the baseline lists them. A migration doesn't import the code, so that what it did stays put.
ACTOR_KINDS = ("a person at the client", "the Warden", "an instance", "a module", "a model")

# One lock for each member. The path takes it before it reads, and the trigger for any other insert.
# Its key is its own hash of the two names, in a JSON array so that no two pairs give one text.
LOCK_MEMBER = """
CREATE FUNCTION record.lock_member(client text, member text) RETURNS void LANGUAGE sql
RETURN pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(pg_catalog.json_build_array(client, member)::text, 1))
"""
# The number is given under the lock, so it's the order in which the entries are there to be read.
GIVE_MEMBER_NUMBER = """
CREATE FUNCTION record.give_member_number() RETURNS trigger LANGUAGE plpgsql SET search_path = ''
AS $$
BEGIN
  PERFORM record.lock_member(NEW.client, NEW.member);
  SELECT coalesce(max(e.number), 0) + 1 INTO NEW.number
    FROM record.member_entries e WHERE e.client = NEW.client AND e.member = NEW.member;
  RETURN NEW;
END
$$
"""
# `record.refuse_change` is the baseline's.
TRIGGERS = {
    "give_member_number": (
        "BEFORE INSERT ON record.member_entries FOR EACH ROW",
        "record.give_member_number()",
    ),
    "refuse_change": (
        "BEFORE UPDATE OR DELETE OR TRUNCATE ON record.member_entries FOR EACH STATEMENT",
        "record.refuse_change()",
    ),
}


def upgrade() -> None:
    op.create_table(
        "member_entries",
        sa.Column("client", sa.Text(), nullable=False),
        sa.Column("member", sa.Text(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("by_kind", sa.Text(), nullable=False),
        sa.Column("by_name", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone", sa.Text(), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("client", "member", "number", name="member_entries_in_order"),
        sa.UniqueConstraint("client", "member", "kind", "name", name="member_entries_by_key"),
        sa.CheckConstraint(f"by_kind IN {ACTOR_KINDS!r}", name="member_entries_by_kind_is_known"),
        sa.CheckConstraint(r"by_name ~ '\S'", name="member_entries_by_name_is_a_name"),
        sa.CheckConstraint(r"client ~ '\S'", name="member_entries_client_is_a_name"),
        sa.CheckConstraint(r"member ~ '\S'", name="member_entries_member_is_a_name"),
        schema="record",
    )
    for function in (LOCK_MEMBER, GIVE_MEMBER_NUMBER):
        op.execute(function)
    for name, (when, function) in TRIGGERS.items():
        op.execute(f"CREATE TRIGGER {name} {when} EXECUTE FUNCTION {function}")
        # Always, so that a session can't pass over it with `session_replication_role`.
        op.execute(f"ALTER TABLE record.member_entries ENABLE ALWAYS TRIGGER {name}")


def downgrade() -> None:
    op.execute("LOCK TABLE record.member_entries IN ACCESS EXCLUSIVE MODE")
    held = op.get_bind().execute(sa.text("SELECT EXISTS (SELECT FROM record.member_entries)"))
    if held.scalar_one():
        raise RuntimeError(
            "the record holds entries about members, and taking this back loses them"
        )
    op.execute("DROP TABLE record.member_entries")
    op.execute("DROP FUNCTION record.give_member_number()")
    op.execute("DROP FUNCTION record.lock_member(text, text)")
