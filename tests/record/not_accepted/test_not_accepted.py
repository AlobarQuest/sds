"""The record keeps the client's not accepting a round in a `NotAccepted` entry at Release, with
its reason if it has one, and reads it back as it was (D-132)."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import ConflictError
from tests.record.not_accepted.conftest import REASON, not_accepted_of


@pytest.mark.parametrize("reason", [REASON, None])
def test_its_row_holds_the_reason_and_reads_back_equal(database, record, work, reason):
    entry = not_accepted_of(work, reason)
    record.add(entry)
    [(kind, stage, name, body)] = database.rows(work, "kind, stage, name, body")
    assert (kind, stage, name) == ("NotAccepted", "Release", "")
    assert body == {"reason": reason}
    assert list(record.entries(work)) == [entry]
    assert list(database.record().entries(work)) == [entry]


def test_a_second_one_with_another_reason_in_the_same_round_is_a_conflict(either, work):
    entry = not_accepted_of(work)
    either.add(entry)
    with pytest.raises(ConflictError):
        either.add(replace(entry, reason="another reason"))
    assert list(either.entries(work)) == [entry]


def test_the_same_one_again_adds_nothing(either, work):
    entry = not_accepted_of(work)
    either.add(entry)
    either.add(entry)
    assert list(either.entries(work)) == [entry]


def test_one_in_each_round_is_kept(either, work):
    entries = [not_accepted_of(work, round=1), not_accepted_of(work, None, round=2)]
    for entry in entries:
        either.add(entry)
    assert list(either.entries(work)) == entries
