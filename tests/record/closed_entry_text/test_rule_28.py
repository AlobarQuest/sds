"""Rule 28: SDS only ever adds to the record, so a `Closed` or `Cancelled` row stored before its
entry held a text, with an empty body, is never rewritten: it still reads, as an entry with no
text. A text, when there is one, comes back as it was added."""

import pytest

from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.stages import Stage
from sds.record.rows import rows_for
from sds.record.samples import CLIENT, NOON, WARDEN

BY = {Closed: WARDEN, Cancelled: CLIENT}
IDS = [kind.__name__ for kind in BY]


def stored(kind, work, account=None):
    return kind(work=work, stage=Stage.VERIFY, round=1, by=BY[kind], at=NOON, account=account)


def row_with_body(entry, body):
    rows = rows_for(entry)
    return rows.row_of(entry) | {"number": 1, "body": body}


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_rule_28_a_row_stored_with_an_empty_body_still_reads_with_no_text(kind):
    entry = stored(kind, "work-1")
    read = rows_for(entry).entry_of(row_with_body(entry, {}))
    assert read == entry
    assert read.account is None


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_rule_28_an_entry_with_no_text_is_stored_with_an_empty_body(kind):
    entry = stored(kind, "work-1")
    assert rows_for(entry).row_of(entry)["body"] == {}


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_rule_28_a_text_comes_back_as_it_was_added(kind):
    entry = stored(kind, "work-1", account='Make had made "é", \U0001f600, \\, and a\nline')
    row = rows_for(entry).row_of(entry)
    assert rows_for(entry).entry_of(row | {"number": 1}) == entry


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_rule_28_the_database_keeps_an_empty_body_and_reads_it_back(record, work, kind):
    entry = stored(kind, work)
    record.add(entry)
    assert record.entries(work) == (entry,)
    assert record.entries(work)[0].account is None


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_rule_28_the_database_keeps_a_text_and_reads_it_back(record, work, kind):
    entry = stored(kind, work, account="Verify's check hadn't given its line")
    record.add(entry)
    assert record.entries(work) == (entry,)
