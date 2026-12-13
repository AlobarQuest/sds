"""The record keeps the stuck entry, and refuses one that names no reply in its place (HQ decision
D-127)."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Stuck
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedStuckError, UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import INSTANCE, MODULE, NOON
from tests.orchestrator.conftest import InMemoryRecord

PLACE = {"stage": Stage.RELEASE, "round": 2, "at": NOON}
REFUSED = "names no reply in the record at its work, stage, and round"


def _stuck(work, call_name="merge", **changes):
    return Stuck(**({"work": work} | PLACE | changes), by=INSTANCE, call_name=call_name)


def _call_and_reply(work, call_name="merge", **changes):
    place = {"work": work} | PLACE | changes
    call = ModuleCall(name=call_name, ask="merge", module="module-1")
    reply = Reply(MODULE, "the refusal")
    return (
        Called(**place, by=INSTANCE, call=call),
        Replied(**place, by=MODULE, call_name=call_name, reply=reply),
    )


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def test_it_comes_back_whole(work):
    entry = _stuck(work)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_its_row_holds_the_call_name_as_its_name_and_no_body(work):
    row = row_of(_stuck(work))
    assert (row["name"], row["body"]) == ("merge", {})


@pytest.mark.parametrize(
    "stage",
    [stage for stage in Stage if stage not in (Stage.MAKE, Stage.RELEASE, Stage.WATCH_AND_REPORT)],
)
def test_a_row_at_another_stage_cant_be_read(work, stage):
    row = row_of(_stuck(work)) | {"stage": stage.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


def test_a_row_at_watch_and_report_is_read(work):
    """Work is stuck at Watch and report too, and the Warden retries it there (D-158)."""
    entry = _stuck(work, stage=Stage.WATCH_AND_REPORT)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_it_is_added_after_the_reply_it_names(either, work):
    entries = (*_call_and_reply(work), _stuck(work))
    for entry in entries:
        either.add(entry)
    assert tuple(either.entries(work)) == entries


ELSEWHERE = {
    "no call or reply": lambda work: (),
    "a call with no reply": lambda work: _call_and_reply(work)[:1],
    "a reply under another call name": lambda work: _call_and_reply(work, "another"),
    "a reply in another round": lambda work: _call_and_reply(work, round=1),
    "a reply at another stage": lambda work: _call_and_reply(work, stage=Stage.VERIFY),
}


@pytest.mark.parametrize("kept", ELSEWHERE)
def test_one_that_names_no_reply_in_its_place_is_refused(either, work, kept):
    before = ELSEWHERE[kept](work)
    for entry in before:
        either.add(entry)
    with pytest.raises(RefusedStuckError) as refused:
        either.add(_stuck(work))
    assert REFUSED in str(refused.value)
    assert tuple(either.entries(work)) == before


def test_a_reply_of_another_work_doesnt_count(either, work):
    other = f"{work}-other"
    for entry in _call_and_reply(other):
        either.add(entry)
    with pytest.raises(RefusedStuckError):
        either.add(_stuck(work))
    assert tuple(either.entries(work)) == ()


def test_the_refusal_doesnt_repeat_the_call_name(either, work):
    with pytest.raises(RefusedStuckError) as refused:
        either.add(_stuck(work, "a-call-name-of-its-own"))
    assert "a-call-name-of-its-own" not in str(refused.value)


def test_a_repeat_is_still_a_repeat(either, work):
    for entry in (*_call_and_reply(work), _stuck(work)):
        either.add(entry)
    either.add(replace(_stuck(work), at=NOON.replace(hour=13)))
    assert len(either.entries(work)) == 3
