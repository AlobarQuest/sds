"""Rule 28, across a loss: a record restored from its backup is the record that was backed up, and
what refuses an edit or a removal is restored with it. Real PostgreSQL and its own tools."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.checks.result import Answer
from sds.record.samples import every_kind
from tests.landlord.restore.conftest import MEMBER, WORKS

EVERY_ROW = {
    "entries": "SELECT * FROM record.entries ORDER BY work, number",
    "member_entries": "SELECT * FROM record.member_entries ORDER BY client, member, number",
    "migrations": "SELECT * FROM public.alembic_version",
}
CHANGES = [
    f"{change} {table}{rest}"
    for table in ("record.entries", "record.member_entries")
    for change, rest in (
        ("UPDATE", " SET by_name = 'x'"),
        ("DELETE FROM", ""),
        ("TRUNCATE", ""),
    )
]


def every_row(database):
    with database.engine("owner").connect() as connection:
        return {
            name: [tuple(row) for row in connection.execute(text(query))]
            for name, query in EVERY_ROW.items()
        }


def test_rule_28_a_restored_record_is_equal_and_still_only_added_to(recording):
    before = every_row(recording.record)
    assert before["entries"] and before["member_entries"]
    key = recording.backed_up()
    empty = recording.server.make_database()
    result = recording.restore(key, empty)
    assert (result.answer, result.reason) == (Answer.PASSED, "")
    assert every_row(empty) == before
    for work in WORKS:
        assert empty.record().entries(work) == recording.record.record().entries(work)
    assert empty.member_record().entries(MEMBER) == recording.record.member_record().entries(MEMBER)
    for role in ("running", "owner", None):
        for change in CHANGES:
            with pytest.raises(DBAPIError), empty.engine(role).begin() as connection:
                connection.execute(text(change))
    # A session that passes over triggers is refused too, as on the live record.
    for change in CHANGES:
        with (
            pytest.raises(DBAPIError, match="only added to"),
            empty.engine().begin() as connection,
        ):
            connection.execute(text("SET LOCAL session_replication_role = replica"))
            connection.execute(text(change))
    assert every_row(empty) == before
    new = every_kind("made-up-work-after")
    for entry in new:
        empty.record().add(entry)
    assert empty.record().entries("made-up-work-after") == new
    empty.close()
