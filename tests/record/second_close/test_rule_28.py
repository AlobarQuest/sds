"""Rule 28 and D-153: SDS only ever adds to the record, so a `Closed` row named "", as every close
stored before the second close is, still reads as a first close. The second close is a new row under
the name of the stop it ends, "second" for the first stop and "second <n>" for stop n from 2, so it
never collides with a first close at the same place, or with another second close; a row of any
other name can't be read."""

import pytest

from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import rows_for
from sds.record.samples import NOON, WARDEN

ACCOUNT = "Watch and report left no round branch"


def closed(work, ends_stop=None, account=ACCOUNT):
    return Closed(
        work=work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=WARDEN,
        at=NOON,
        account=account,
        ends_stop=ends_stop,
    )


def stored_row(entry, **changes):
    return rows_for(entry).row_of(entry) | {"number": 1} | changes


@pytest.mark.parametrize("body", [{}, {"account": ACCOUNT}])
def test_rule_28_a_row_named_empty_still_reads_as_a_first_close(body):
    entry = closed("work-1", account=body.get("account"))
    read = rows_for(entry).entry_of(stored_row(entry, name="", body=body))
    assert read == entry
    assert not read.second


def test_rule_28_a_first_close_is_stored_as_every_close_was_before():
    entry = closed("work-1")
    row = rows_for(entry).row_of(entry)
    assert (row["name"], row["body"]) == ("", {"account": ACCOUNT})


def test_rule_28_the_second_close_is_stored_under_its_name_and_reads_back():
    entry = closed("work-1", ends_stop=1)
    row = rows_for(entry).row_of(entry)
    assert (row["name"], row["body"]) == ("second", {"account": ACCOUNT})
    read = rows_for(entry).entry_of(row | {"number": 1})
    assert read == entry
    assert (read.second, read.ends_stop) == (True, 1)


def test_rule_28_the_second_close_of_a_later_stop_is_stored_under_its_number_and_reads_back():
    entry = closed("work-1", ends_stop=2)
    row = rows_for(entry).row_of(entry)
    assert (row["name"], row["body"]) == ("second 2", {"account": ACCOUNT})
    read = rows_for(entry).entry_of(row | {"number": 1})
    assert read == entry
    assert read.ends_stop == 2


@pytest.mark.parametrize(
    "name",
    ["2", "Second", "second ", "third", "1", "second 0", "second 1", "second x", "second 02"],
)
def test_rule_28_a_row_of_any_other_name_cant_be_read(name):
    entry = closed("work-1")
    with pytest.raises(UnreadableEntryError):
        rows_for(entry).entry_of(stored_row(entry, name=name))


def test_rule_28_the_database_keeps_a_first_and_a_second_close_at_one_place(record, work):
    first, second, later = closed(work), closed(work, ends_stop=1), closed(work, ends_stop=2)
    for entry in (first, second, later):
        record.add(entry)
    assert record.entries(work) == (first, second, later)
    assert [entry.ends_stop for entry in record.entries(work)] == [None, 1, 2]
