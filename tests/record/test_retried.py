"""The record keeps the Warden's retry, and refuses one that names neither a stuck entry nor a
reply in its place (HQ decisions D-127, D-144, D-145, D-157 A)."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedRetriedError, UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import INSTANCE, MODULE, NOON, WARDEN
from tests.orchestrator.conftest import InMemoryRecord

PLACE = {"stage": Stage.RELEASE, "round": 2, "at": NOON}
REFUSED = (
    "names neither a kept stuck entry nor a kept reply at Make, Verify, Release, or Watch and "
    "report, nor a kept try of a draft at Propose, "
    "nor a kept stop at Make, Verify, Release, or Watch and report, at its work, stage, round"
)


def _retried(work, call_name="merge", **changes):
    return Retried(**({"work": work} | PLACE | changes), by=WARDEN, call_name=call_name)


def _stuck(work, call_name="merge", **changes):
    """The call, its reply, and the stuck entry that names it."""
    place = {"work": work} | PLACE | changes
    call = ModuleCall(name=call_name, ask="merge", module="module-1")
    reply = Reply(MODULE, "the refusal")
    return (
        Called(**place, by=INSTANCE, call=call),
        Replied(**place, by=MODULE, call_name=call_name, reply=reply),
        Stuck(**place, by=INSTANCE, call_name=call_name),
    )


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def test_it_comes_back_whole(work):
    entry = _retried(work)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_its_row_holds_the_call_name_as_its_name_and_no_body(work):
    row = row_of(_retried(work))
    assert (row["name"], row["body"]) == ("merge", {})


@pytest.mark.parametrize(
    "stage",
    [Stage.INTAKE, Stage.DECIDE],
)
def test_a_row_at_another_stage_cant_be_read(work, stage):
    row = row_of(_retried(work)) | {"stage": stage.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


def test_a_row_at_propose_is_read(work):
    """It names the draft's try it follows. No release writes one before the last one reads it."""
    entry = _retried(work, "3", stage=Stage.PROPOSE)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_a_row_at_watch_and_report_is_read(work):
    """Work is stuck at Watch and report too, and the Warden retries it there (D-158)."""
    entry = _retried(work, stage=Stage.WATCH_AND_REPORT)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_it_is_added_after_the_stuck_entry_it_names(either, work):
    entries = (*_stuck(work), _retried(work))
    for entry in entries:
        either.add(entry)
    assert tuple(either.entries(work)) == entries


ELSEWHERE = {
    "nothing": lambda work: (),
    "a reply in another round": lambda work: _stuck(work, round=1)[:2],
    "a stuck entry under another call name": lambda work: _stuck(work, "another"),
    "a stuck entry in another round": lambda work: _stuck(work, round=1),
}


@pytest.mark.parametrize("kept", ELSEWHERE)
def test_one_that_names_no_stuck_entry_or_reply_in_its_place_is_refused(either, work, kept):
    before = ELSEWHERE[kept](work)
    for entry in before:
        either.add(entry)
    with pytest.raises(RefusedRetriedError) as refused:
        either.add(_retried(work))
    assert REFUSED in str(refused.value)
    assert tuple(either.entries(work)) == before


def test_a_stuck_entry_of_another_work_doesnt_count(either, work):
    for entry in _stuck(f"{work}-other"):
        either.add(entry)
    with pytest.raises(RefusedRetriedError):
        either.add(_retried(work))
    assert tuple(either.entries(work)) == ()


def test_the_refusal_doesnt_repeat_the_call_name(either, work):
    with pytest.raises(RefusedRetriedError) as refused:
        either.add(_retried(work, "a-call-name-of-its-own"))
    assert "a-call-name-of-its-own" not in str(refused.value)


def test_a_repeat_is_still_a_repeat(either, work):
    for entry in (*_stuck(work), _retried(work)):
        either.add(entry)
    either.add(replace(_retried(work), at=NOON.replace(hour=13)))
    assert len(either.entries(work)) == 4
