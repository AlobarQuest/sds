"""Rule 28: the read adds no entry and changes none, whatever it gives out."""

import pytest
from sqlalchemy import text

from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord, HoldUnreadError
from tests.orchestrator.held_updates.conftest import (
    ANOTHER_DEPENDENCY,
    MEMBER,
    a_work,
    add_all,
    held_update_work,
    proposed,
)

TABLES = ("record.entries", "record.member_entries")


def every_row(postgres):
    with postgres.database.engine("owner").connect() as connection:
        statements = {table: text(f"SELECT * FROM {table} ORDER BY number") for table in TABLES}
        return {
            table: [tuple(row) for row in connection.execute(statement)]
            for table, statement in statements.items()
        }


def test_rule_28_the_read_adds_and_changes_no_row(postgres):
    add_all(postgres, *held_update_work(a_work()))
    before = every_row(postgres)
    assert len(HeldUpdatesOnTheRecord(postgres).held_updates(MEMBER)) == 1
    assert every_row(postgres) == before


def test_rule_28_a_read_that_raises_adds_and_changes_no_row(postgres):
    work = a_work()
    add_all(postgres, *held_update_work(work), proposed(work, 2, ANOTHER_DEPENDENCY))
    before = every_row(postgres)
    with pytest.raises(HoldUnreadError):
        HeldUpdatesOnTheRecord(postgres).held_updates(MEMBER)
    assert every_row(postgres) == before


def test_rule_28_the_read_leaves_every_works_entries_as_they_were(work_list):
    add_all(work_list, *held_update_work(a_work()))
    before = {work: work_list.entries(work) for work in work_list.works()}
    HeldUpdatesOnTheRecord(work_list).held_updates(MEMBER)
    assert {work: work_list.entries(work) for work in work_list.works()} == before


def test_rule_28_the_read_offers_nothing_but_reading():
    assert {name for name in dir(HeldUpdatesOnTheRecord) if not name.startswith("_")} == {
        "held_updates"
    }
