"""Rule 28, for the record's backup: a night's entry is only ever added, and once."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import ConflictError
from tests.instance.run.record_backup.conftest import A_DAY, NIGHT


def test_rule_28_a_later_night_adds_an_entry_and_changes_none(a_lane, clock, record):
    a_lane().report(clock())
    kept = list(record.kept)
    clock.now = NIGHT + A_DAY
    a_lane().report(clock())
    assert record.kept[:1] == kept
    assert len(record.kept) == 2


def test_rule_28_a_night_entered_cant_be_entered_as_another_backup(a_lane, clock, record):
    a_lane().report(clock())
    [entry] = record.kept
    with pytest.raises(ConflictError):
        record.add(replace(entry, size=entry.size + 1))
    assert record.kept == [entry]
