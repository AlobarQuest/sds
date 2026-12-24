"""Which works a pass reads: a finished one once after a start, and again only when an entry is
added to it, whoever adds it; and what leaves the memory."""

import sys

import pytest

from sds.instance.alarm import AT_ITS_END
from sds.instance.outside import GISTS, PostgresRecordOfWork
from sds.orchestrator.entries import Moved, Stopped
from sds.orchestrator.held_updates import HOLDS
from sds.orchestrator.stages import LAST, Stage
from sds.record.errors import UnreadableEntryError
from sds.record.work_deletion import Deleted, delete_shown, shown
from sds.record.work_list import Gist, UnreadWork
from sds.record.works_in_memory import WorksInMemory
from tests.instance.conftest import INSTANCE, START
from tests.orchestrator.held_updates.conftest import MEMBER, lifted
from tests.record.pages.conftest import finished_work, renamed


def deleted(fresh, work):
    engine = fresh.engine("owner")
    with engine.connect() as connection:
        held = shown(connection, work)
    assert delete_shown(engine, held, "client-1").answer is Deleted.PASSED


def test_a_second_pass_with_nothing_new_reads_no_finished_work(runner, finishes, reads):
    finishes("done-a")
    finishes("done-b")
    runner.one_pass()
    assert (reads.count("done-a"), reads.count("done-b")) == (1, 1)
    reads.clear()
    runner.one_pass()
    assert reads == []


def test_a_finished_work_is_read_again_once_an_entry_is_added_to_it(
    runner, finishes, reads, elsewhere
):
    finishes("done-a")
    finishes("done-b")
    runner.one_pass()
    reads.clear()
    elsewhere.add(lifted("done-a"))
    runner.one_pass()
    assert reads == ["done-a"]
    reads.clear()
    runner.one_pass()
    assert reads == []


def test_the_memory_gives_what_a_read_of_the_record_gives_as_a_work_goes_on(
    record, elsewhere, fresh
):
    plain = PostgresRecordOfWork(fresh.engine("running"))
    for entry in renamed(finished_work(), "work-a"):
        elsewhere.add(entry)
        assert record.entries("work-a") == plain.entries("work-a")
        for gist in GISTS:
            assert record.gists(gist) == plain.gists(gist), gist.name
    assert record.gists(AT_ITS_END) == {"work-a": ()}
    # Its entries aren't kept, and they're still given whole.
    assert record.entries("work-a") == plain.entries("work-a")


def test_a_work_deleted_leaves_the_memory(runner, record, finishes, fresh, reads):
    finishes("done-a")
    finishes("done-b")
    runner.one_pass()
    deleted(fresh, "done-a")
    assert set(record.gists(AT_ITS_END)) >= {"done-b"}
    assert "done-a" not in record.gists(AT_ITS_END)
    assert record.entries("done-a") == ()
    reads.clear()
    runner.one_pass()
    assert "done-a" not in reads


def test_a_work_that_began_again_as_long_and_at_the_same_time_is_read_again(
    record, fresh, elsewhere
):
    def arrived(stage):
        return Moved(work="work-a", stage=stage, round=1, by=INSTANCE, at=START)

    elsewhere.add(arrived(LAST))
    assert [entry.stage for entry in record.entries("work-a")] == [LAST]
    assert record.gists(AT_ITS_END) == {"work-a": None}
    kept = record._list._kept["work-a"]
    deleted(fresh, "work-a")
    elsewhere.add(arrived(Stage.MAKE))
    assert [entry.stage for entry in record.entries("work-a")] == [Stage.MAKE]
    # A list sees it too.
    record._list._kept["work-a"] = kept
    record.gists(AT_ITS_END)
    assert record._list._kept["work-a"] is not kept


def test_a_work_whose_gist_raises_is_unread_and_holds_back_no_other(record, finishes, monkeypatch):
    def raises(work, entries):
        if work == "done-a":
            raise ValueError("zz-made-up")
        return "whole"

    broken = Gist("a broken gist", raises)
    monkeypatch.setattr(record._list, "_gists", (HOLDS, broken))
    finishes("done-a")
    finishes("done-b")
    for _ in range(2):
        given = record.gists(broken)
        assert given["done-b"] == "whole"
        unread = given["done-a"]
        assert isinstance(unread, UnreadWork)
        assert unread.member == MEMBER
        assert "zz" not in str(unread.error)
        with pytest.raises(UnreadableEntryError):
            raise unread.error
    assert not isinstance(record.gists(HOLDS)["done-a"], UnreadWork)


def test_the_runners_record_keeps_every_gist_there_is():
    declared = {
        value
        for name, module in tuple(sys.modules.items())
        if name.startswith("sds.")
        for value in vars(module).values()
        if type(value) is Gist and name != WorksInMemory.__module__
    }
    assert set(GISTS) == declared


def test_a_stop_added_to_a_finished_work_is_acted_on_in_the_next_pass(
    runner, finishes, elsewhere, hub
):
    finishes("done-a")
    runner.one_pass()
    before = len(hub.sent)
    elsewhere.add(
        Stopped(work="done-a", stage=LAST, round=1, by=INSTANCE, at=START, reason="made up")
    )
    runner.one_pass()
    assert "Work stopped at Watch and report: done-a" in [
        alert["title"] for alert in hub.sent[before:]
    ]
