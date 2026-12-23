"""Rule 28: reading the record adds no row and changes none, whatever the read gives out."""

from sqlalchemy import text

from sds.members_and_directives.coverage import Unread
from tests.record.reading.conftest import asked_for, requested_by_another, something_happened

TABLES = ("record.entries", "record.member_entries")


def every_row(fresh):
    with fresh.engine("owner").connect() as connection:
        statements = {table: text(f"SELECT * FROM {table} ORDER BY number") for table in TABLES}
        return {
            table: [tuple(row) for row in connection.execute(statement)]
            for table, statement in statements.items()
        }


def test_rule_28_reading_a_clients_works_adds_and_changes_no_row(read, fresh, insert, make_flow):
    asked_for(make_flow("work-a"))
    something_happened(make_flow("work-b"))
    with fresh.engine("owner").begin() as connection:
        insert(connection, "work-c", kind="NotAKind")
    before = every_row(fresh)
    assert len(read()) == 3
    assert every_row(fresh) == before


def test_rule_28_a_read_that_couldnt_check_adds_and_changes_no_row(read, fresh, make_flow):
    asked_for(make_flow("work-a"))
    requested_by_another(make_flow("work-theirs"))
    before = every_row(fresh)
    assert type(read()) is Unread
    assert every_row(fresh) == before


def test_rule_28_the_work_list_offers_nothing_but_reading(work_list):
    assert {name for name in dir(work_list) if not name.startswith("_")} == {
        "works",
        "entries",
        "opening",
    }
