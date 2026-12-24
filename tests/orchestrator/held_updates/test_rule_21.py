"""Rule 21: a work the read can't see makes the whole read raise, so it's never "not held", and
reading again does no harm and gives the same answer."""

import pytest

from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord
from sds.record.errors import UnreadableEntryError
from sds.record.work_list import read_each
from tests.orchestrator.held_updates.conftest import (
    ANOTHER_DEPENDENCY,
    ANOTHER_MEMBER,
    MEMBER,
    a_work,
    add_all,
    held,
    held_update_work,
    requested,
)


def test_rule_21_a_work_whose_entries_cant_be_read_makes_the_read_raise(postgres, insert):
    add_all(postgres, *held_update_work(a_work()))
    with postgres.database.engine("owner").begin() as connection:
        insert(connection, a_work(), kind="NotAKind")
    with pytest.raises(UnreadableEntryError):
        HeldUpdatesOnTheRecord(postgres).held_updates(MEMBER)


def test_rule_21_a_work_the_double_cant_read_makes_the_read_raise():
    class CantRead:
        def works(self):
            return ("work-a",)

        def entries(self, work):
            raise UnreadableEntryError("a row that can't be read")

        def opening(self, work):
            raise UnreadableEntryError("a row that can't be read")

        def gists(self, gist, named=None):
            return read_each(self, gist, named)

    with pytest.raises(UnreadableEntryError):
        HeldUpdatesOnTheRecord(CantRead()).held_updates(MEMBER)


def test_rule_21_another_members_work_that_cant_be_read_holds_back_that_member_alone(
    postgres, insert
):
    mine, theirs = a_work(), a_work()
    add_all(postgres, *held_update_work(mine), requested(theirs, ANOTHER_MEMBER))
    with postgres.database.engine("owner").begin() as connection:
        insert(connection, theirs, kind="NotAKind")
    read = HeldUpdatesOnTheRecord(postgres)
    [update] = read.held_updates(MEMBER)
    assert update.work == mine
    with pytest.raises(UnreadableEntryError):
        read.held_updates(ANOTHER_MEMBER)


def test_rule_21_reading_twice_gives_the_same_answer(work_list):
    first, second = a_work(), a_work()
    add_all(work_list, *held_update_work(first), held(first, round=2))
    add_all(work_list, *held_update_work(second, dependency=ANOTHER_DEPENDENCY))
    read = HeldUpdatesOnTheRecord(work_list)
    once = read.held_updates(MEMBER)
    assert len(once) == 3
    assert read.held_updates(MEMBER) == once
