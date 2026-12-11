"""Rule 28 and D-153: SDS only ever adds to the record, so a `Stopped` row stored before stops were
numbered, with the name "", is never rewritten: it still reads, as the first stop at its place. A
later stop at the same place is a new row, named by its number."""

import pytest

from sds.orchestrator.entries import Stopped
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import rows_for
from sds.record.samples import INSTANCE, NOON


def stopped(work, number=1):
    return Stopped(
        work=work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=INSTANCE,
        at=NOON,
        reason="a stop",
        number=number,
    )


def stored_row(entry, **changes):
    return rows_for(entry).row_of(entry) | {"number": 1} | changes


def test_rule_28_a_row_stored_before_stops_were_numbered_still_reads_as_the_first():
    entry = stopped("work-1")
    row = stored_row(entry, name="", body={"reason": "a stop"})
    read = rows_for(entry).entry_of(row)
    assert read == entry
    assert read.number == 1


def test_rule_28_the_first_stop_is_stored_as_every_stop_was_before():
    row = rows_for(stopped("work-1")).row_of(stopped("work-1"))
    assert (row["name"], row["body"]) == ("", {"reason": "a stop"})


def test_rule_28_a_later_stop_is_stored_under_its_number_and_reads_back():
    entry = stopped("work-1", number=2)
    row = rows_for(entry).row_of(entry)
    assert (row["name"], row["body"]) == ("2", {"reason": "a stop"})
    assert rows_for(entry).entry_of(row | {"number": 1}) == entry


@pytest.mark.parametrize("name", ["1", "02", "two", " 2"])
def test_rule_28_a_row_whose_name_isnt_a_stops_cant_be_read(name):
    entry = stopped("work-1")
    with pytest.raises(UnreadableEntryError):
        rows_for(entry).entry_of(stored_row(entry, name=name))


def test_rule_28_the_database_keeps_both_stops_at_one_place(record, work):
    first, second = stopped(work), stopped(work, number=2)
    record.add(first)
    record.add(second)
    assert record.entries(work) == (first, second)
    assert [entry.number for entry in record.entries(work)] == [1, 2]
