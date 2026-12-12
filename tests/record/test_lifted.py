"""The record keeps the Warden's lift of a hold whole, in memory and on PostgreSQL, and a row that
isn't one can't be read (rule 36, D-156). The entry itself refuses any stage but Watch and report,
and any actor but the Warden."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Lifted
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import NOON, WARDEN
from tests.orchestrator.conftest import InMemoryRecord


def _lifted(work, **changes):
    place = {"work": work, "stage": Stage.WATCH_AND_REPORT, "round": 2, "at": NOON}
    return Lifted(**(place | changes), by=WARDEN)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def test_it_comes_back_whole(work):
    entry = _lifted(work)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_its_row_has_no_name_and_no_body(work):
    row = row_of(_lifted(work))
    assert (row["kind"], row["name"], row["body"]) == ("Lifted", "", {})


def test_it_is_added_and_read_back(either, work):
    either.add(_lifted(work))
    assert tuple(either.entries(work)) == (_lifted(work),)


def test_a_repeat_is_still_a_repeat(either, work):
    either.add(_lifted(work))
    either.add(replace(_lifted(work), at=NOON.replace(hour=13)))
    assert len(either.entries(work)) == 1


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_a_row_at_another_stage_cant_be_read(work, stage):
    row = row_of(_lifted(work)) | {"stage": stage.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_it_is_refused_at_any_stage_but_watch_and_report(work, stage):
    with pytest.raises(ValueError, match="^the Warden lifts a hold only at Watch and report$"):
        _lifted(work, stage=stage)
