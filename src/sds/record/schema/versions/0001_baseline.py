"""The record's schema, as it starts."""

from importlib import import_module
from typing import cast

import sqlalchemy as sa
from alembic.operations import Operations

revision = "0001_baseline"
down_revision = None

op = cast(Operations, import_module("alembic.op"))

ACTOR_KINDS = ("a person at the client", "the Warden", "an instance", "a module", "a model")

# One lock for each work. The path takes it before it reads, and the trigger for any other insert.
LOCK_WORK = """
CREATE FUNCTION record.lock_work(work text) RETURNS void LANGUAGE sql
RETURN pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(work, 0))
"""
# The number is given under the lock, so it's the order in which the entries are there to be read.
GIVE_NUMBER = """
CREATE FUNCTION record.give_number() RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  PERFORM record.lock_work(NEW.work);
  SELECT coalesce(max(e.number), 0) + 1 INTO NEW.number
    FROM record.entries e WHERE e.work = NEW.work;
  RETURN NEW;
END
$$
"""
REFUSE_CHANGE = """
CREATE FUNCTION record.refuse_change() RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  RAISE EXCEPTION 'the record is only added to'
    USING ERRCODE = 'integrity_constraint_violation';
END
$$
"""
TRIGGERS = {
    "give_number": "BEFORE INSERT ON record.entries FOR EACH ROW",
    "refuse_change": "BEFORE UPDATE OR DELETE OR TRUNCATE ON record.entries FOR EACH STATEMENT",
}


def upgrade() -> None:
    op.execute("CREATE SCHEMA record")
    op.create_table(
        "entries",
        sa.Column("work", sa.Text(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("round", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("by_kind", sa.Text(), nullable=False),
        sa.Column("by_name", sa.Text(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("zone", sa.Text(), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("work", "number", name="entries_in_order"),
        sa.UniqueConstraint("work", "stage", "round", "kind", "name", name="entries_by_key"),
        sa.CheckConstraint(f"by_kind IN {ACTOR_KINDS!r}", name="entries_by_kind_is_known"),
        sa.CheckConstraint(r"by_name ~ '\S'", name="entries_by_name_is_a_name"),
        schema="record",
    )
    for function in (LOCK_WORK, GIVE_NUMBER, REFUSE_CHANGE):
        op.execute(function)
    for name, when in TRIGGERS.items():
        op.execute(f"CREATE TRIGGER {name} {when} EXECUTE FUNCTION record.{name}()")
        # Always, so that a session can't pass over it with `session_replication_role`.
        op.execute(f"ALTER TABLE record.entries ENABLE ALWAYS TRIGGER {name}")


def downgrade() -> None:
    op.execute("LOCK TABLE record.entries IN ACCESS EXCLUSIVE MODE")
    held = op.get_bind().execute(sa.text("SELECT EXISTS (SELECT FROM record.entries)"))
    if held.scalar_one():
        raise RuntimeError("the record holds entries, and taking this back loses them")
    op.execute("DROP SCHEMA record CASCADE")
