"""The record keeps the held entry whole, in memory and on PostgreSQL, and a row that isn't one
can't be read (rule 36, D-154). The entry itself refuses any stage but Watch and report, and a
commit that isn't 40 lowercase hex characters. A hold with nothing rolled back has no commit
(D-154 addition 3): its row's body is empty, and a row whose body has no commit reads as one, while
a row stored with a commit reads as it always has (rule 28)."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Held
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import BEFORE, INSTANCE, NOON
from tests.orchestrator.conftest import InMemoryRecord


def _held(work, commit: str | None = BEFORE, **changes):
    place = {"work": work, "stage": Stage.WATCH_AND_REPORT, "round": 2, "at": NOON}
    return Held(**(place | changes), by=INSTANCE, commit=commit)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


@pytest.mark.parametrize("commit", [BEFORE, None], ids=["rolled back", "nothing rolled back"])
def test_it_comes_back_whole(work, commit):
    entry = _held(work, commit)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_its_row_has_no_name_and_holds_the_commit(work):
    row = row_of(_held(work))
    assert (row["kind"], row["name"], row["body"]) == ("Held", "", {"commit": BEFORE})


def test_with_nothing_rolled_back_its_row_has_an_empty_body(work):
    row = row_of(_held(work, None))
    assert (row["kind"], row["name"], row["body"]) == ("Held", "", {})


def test_a_row_stored_with_a_commit_reads_as_it_always_has(work):
    row = {**row_of(_held(work, None)), "body": {"commit": BEFORE}, "number": 1}
    assert entry_of(row) == _held(work)


@pytest.mark.parametrize("commit", [BEFORE, None], ids=["rolled back", "nothing rolled back"])
def test_it_is_added_and_read_back(either, work, commit):
    either.add(_held(work, commit))
    assert tuple(either.entries(work)) == (_held(work, commit),)


def test_a_repeat_is_still_a_repeat(either, work):
    either.add(_held(work))
    either.add(replace(_held(work), at=NOON.replace(hour=13)))
    assert len(either.entries(work)) == 1


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_a_row_at_another_stage_cant_be_read(work, stage):
    row = row_of(_held(work)) | {"stage": stage.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


@pytest.mark.parametrize("commit", ["7" * 39, "7" * 41, "G" * 40, "A" * 40, "", 7, None])
def test_a_row_with_a_commit_that_isnt_one_cant_be_read(work, commit):
    row = row_of(_held(work)) | {"body": {"commit": commit}, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.WATCH_AND_REPORT])
def test_it_is_refused_at_any_stage_but_watch_and_report(work, stage):
    with pytest.raises(ValueError, match="^work is held only at Watch and report$"):
        _held(work, stage=stage)


@pytest.mark.parametrize("commit", ["7" * 39, "7" * 41, "g" * 40, "A" * 40, "", 7])
def test_it_is_refused_with_a_commit_that_isnt_40_lowercase_hex(work, commit):
    with pytest.raises(
        ValueError, match="^a hold names the commit the app is back on, 40 lowercase hex, or none$"
    ):
        replace(_held(work), commit=commit)


def test_it_says_it_was_rolled_back_the_commit_it_runs_and_the_hold(work):
    assert _held(work).said == (
        f"held at Watch and report: the change was rolled back, and the app runs the commit "
        f"before the merge, {BEFORE}, while the default branch follows it with a revert; the "
        "work is held until the Warden lifts the hold"
    )


def test_with_nothing_rolled_back_it_says_the_app_still_runs_the_failed_release(work):
    assert _held(work, None).said == (
        "held at Watch and report: the app failed its health check after the release, and nothing "
        "was rolled back, since a revert doesn't undo the setting the release changed: the app "
        "still runs the failed release, and the setting's change stays. Nothing is retried: the "
        "Warden lifts the hold once the work is closed or cancelled"
    )
