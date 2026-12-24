"""The entry that says a work was deleted: who did, when, and how many entries, and nothing of what
was deleted. It's read, and nothing writes one yet."""

import json
from dataclasses import replace

import pytest

from sds.instance.runner import _moves
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.place import where_it_stands
from sds.record.rows import row_of
from sds.record.samples import CLIENT, INSTANCE, MODEL, MODULE, NOON, WEST, every_kind
from sds.record.work_deletion import Deleted, delete_shown, shown
from sds.record.works_deleted import WorkDeleted, works_deleted_work

WORK = works_deleted_work("client-1")
[SAMPLE] = [entry for entry in every_kind(WORK) if type(entry) is WorkDeleted]


def test_it_says_who_deleted_when_and_how_many_and_no_more():
    row = row_of(SAMPLE)
    assert (row["by_kind"], row["name"], row["body"]) == (
        ActorKind.WARDEN.value,
        SAMPLE.deleted_at.isoformat(),
        {"entries": SAMPLE.entries},
    )
    assert json.loads(WORK.removeprefix("works deleted: ")) == ["client-1"]


@pytest.mark.parametrize("by", [CLIENT, INSTANCE, MODULE, MODEL])
def test_no_one_but_the_warden_deletes(by):
    with pytest.raises(ValueError, match="can't be by"):
        replace(SAMPLE, by=by)


@pytest.mark.parametrize("entries", [0, -1, True, "3", None])
def test_it_says_how_many_as_a_whole_number_from_1(entries):
    with pytest.raises(ValueError, match="how many"):
        replace(SAMPLE, entries=entries)


@pytest.mark.parametrize("deleted_at", [None, NOON.replace(tzinfo=None), WEST])
def test_it_says_when_in_utc(deleted_at):
    with pytest.raises(ValueError, match="in UTC"):
        replace(SAMPLE, deleted_at=deleted_at)


def test_two_deletions_are_two_entries_and_neither_moves_through_the_flow(record, work):
    name = works_deleted_work(work)
    first = replace(SAMPLE, work=name)
    second = replace(first, deleted_at=first.deleted_at.replace(year=2027))
    for entry in (first, second, first):
        record.add(entry)
    assert record.entries(name) == (first, second)
    assert where_it_stands(name, record.entries(name)) is None
    assert not _moves(name)


def test_a_deletion_writes_none_yet(new_database):
    """The last release has to read the kind before one is written (rule 29)."""
    database = new_database().in_service()
    for entry in every_kind("work-a"):
        if type(entry).__name__ in ("Requested", "Moved"):
            database.record().add(entry)
    engine = database.engine("owner")
    with engine.connect() as connection:
        held = shown(connection, "work-a")
    assert delete_shown(engine, held).answer is Deleted.PASSED
    assert database.record().entries(works_deleted_work("client-1")) == ()
    assert database.rows("work-a") == []
