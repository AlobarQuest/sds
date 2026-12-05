"""The work's first entry: the one `Requested` or `Happened` of the work, or none."""

from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.place import first_entry
from sds.orchestrator.stages import Stage
from tests.orchestrator.member.conftest import ANOTHER, FIRST_ENTRIES, happened, requested


def test_it_is_the_works_first_entry_through_each_door(flow, door):
    first = FIRST_ENTRIES[door](flow)
    line = StageLine(
        work=flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.instance,
        at=flow.start,
        outcome=Outcome.DONE,
        line="done",
    )
    assert first_entry(flow.work, (line, first)) == first


def test_there_is_none_without_one(flow):
    assert first_entry(flow.work, ()) is None


def test_another_works_first_entry_is_not_this_works(flow, door):
    other = FIRST_ENTRIES[door](flow, work="work-2")
    assert first_entry(flow.work, (other,)) is None
    mine = requested(flow)
    assert first_entry(flow.work, (other, mine)) == mine


def test_there_is_none_when_the_work_has_two(flow):
    assert first_entry(flow.work, (requested(flow), requested(flow, member=ANOTHER))) is None
    assert first_entry(flow.work, (requested(flow), happened(flow))) is None
    assert first_entry(flow.work, (happened(flow), happened(flow))) is None


def test_there_is_none_when_its_member_is_empty(flow, door):
    first = FIRST_ENTRIES[door](flow)
    for empty in ("", "  "):
        # The entry's own check refuses an empty member, so it's set after the entry is made.
        object.__setattr__(first, "member", empty)
        assert first_entry(flow.work, (first,)) is None
