"""Rule 21, the record's part: adding the same entry again is safe, whenever and from wherever."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.entries import ConflictError, Moved, StageLine, Stopped
from sds.record.postgres_record import PostgresRecord
from sds.record.samples import every_kind


def test_rule_21_a_repeat_adds_nothing(record, work):
    entries = every_kind(work)
    for entry in entries + entries:
        record.add(entry)
    for entry in entries:
        record.add(entry)
    assert record.entries(work) == entries


def test_rule_21_a_later_repeat_adds_nothing_and_the_first_time_stays(record, work):
    for entry in every_kind(work):
        record.add(entry)
        record.add(replace(entry, at=entry.at + timedelta(days=1)))
    assert [entry.at for entry in record.entries(work)] == [e.at for e in every_kind(work)]


def test_rule_21_a_repeat_after_a_restart_adds_nothing(database, work):
    for entry in every_kind(work):
        database.record().add(entry)
    database.close()
    for entry in every_kind(work):
        PostgresRecord(database.engine("running")).add(entry)
    assert database.record().entries(work) == every_kind(work)


@pytest.mark.parametrize(
    ("kind", "change"),
    [(Stopped, {"reason": "another"}), (StageLine, {"line": "another"})],
)
def test_rule_21_a_different_entry_at_the_same_key_is_refused(record, work, kind, change):
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    first = next(entry for entry in entries if type(entry) is kind)
    with pytest.raises(ConflictError):
        record.add(replace(first, **change))
    assert record.entries(work) == entries


def test_rule_21_the_same_step_of_other_work_is_not_a_repeat(record, work):
    (first, *_) = every_kind(work)
    assert type(first) is Moved
    record.add(first)
    record.add(replace(first, work=f"{work}-other"))
    assert len(record.entries(work)) == len(record.entries(f"{work}-other")) == 1
