"""The member part: every standing held update of every work whose first entry names the member,
read from the work list in memory and on PostgreSQL alike."""

import pytest

from sds.orchestrator.held_updates import (
    HeldUpdate,
    HeldUpdatesOnTheRecord,
    HoldUnreadError,
    ReadsHeldUpdates,
)
from sds.record.member_entries import MemberName
from tests.orchestrator.held_updates.conftest import (
    ANOTHER_DEPENDENCY,
    ANOTHER_MEMBER,
    DEPENDENCY,
    MEMBER,
    a_work,
    add_all,
    happened,
    held,
    held_update_work,
    lifted,
    proposed,
    requested,
)


def update(work, round=1, dependency=DEPENDENCY):
    return HeldUpdate(work=work, round=round, dependency=dependency.name, new=dependency.new)


def read(work_list, member=MEMBER):
    return HeldUpdatesOnTheRecord(work_list).held_updates(member)


def test_an_empty_record_gives_nothing(work_list):
    assert read(work_list) == ()


def test_work_with_no_proposal_version_gives_nothing(work_list):
    work = a_work()
    add_all(work_list, requested(work), held(work))
    assert read(work_list) == ()


def test_work_whose_proposal_version_has_no_dependency_gives_nothing(work_list):
    work = a_work()
    add_all(work_list, requested(work), proposed(work, dependency=None), held(work))
    assert read(work_list) == ()


def test_a_dependency_update_with_no_hold_gives_nothing(work_list):
    work = a_work()
    add_all(work_list, requested(work), proposed(work))
    assert read(work_list) == ()


def test_one_hold_gives_its_update(work_list):
    work = a_work()
    add_all(work_list, *held_update_work(work))
    assert read(work_list) == (update(work),)


def test_two_rounds_and_two_works_give_each_update(work_list):
    first, second = a_work(), a_work()
    add_all(work_list, *held_update_work(first), lifted(first), held(first, round=2))
    add_all(
        work_list,
        happened(second),
        proposed(second, dependency=ANOTHER_DEPENDENCY),
        held(second),
        held(second, round=2),
    )
    assert set(read(work_list)) == {
        update(first, 2),
        update(second, 1, ANOTHER_DEPENDENCY),
        update(second, 2, ANOTHER_DEPENDENCY),
    }


def test_two_dependencies_across_versions_raise(work_list):
    work = a_work()
    add_all(work_list, *held_update_work(work), proposed(work, 2, ANOTHER_DEPENDENCY))
    with pytest.raises(HoldUnreadError):
        read(work_list)


def test_another_members_works_arent_given(work_list):
    mine, theirs = a_work(), a_work()
    add_all(work_list, *held_update_work(mine))
    add_all(work_list, *held_update_work(theirs, member=ANOTHER_MEMBER))
    assert read(work_list) == (update(mine),)
    assert read(work_list, ANOTHER_MEMBER) == (update(theirs),)


def test_another_clients_member_of_the_same_name_isnt_given(work_list):
    mine, theirs = a_work(), a_work()
    namesake = MemberName(client="client-2", name=MEMBER.name)
    add_all(work_list, *held_update_work(mine))
    add_all(work_list, *held_update_work(theirs, member=namesake))
    assert read(work_list) == (update(mine),)


def test_held_work_that_names_no_member_makes_the_read_raise(work_list):
    """A work that can't say whose it is can't be ruled out as this member's."""
    work = a_work()
    add_all(work_list, proposed(work), held(work))
    with pytest.raises(HoldUnreadError):
        read(work_list)


def test_another_members_work_with_two_updates_doesnt_make_the_read_raise(work_list):
    mine, theirs = a_work(), a_work()
    add_all(work_list, *held_update_work(mine))
    add_all(work_list, *held_update_work(theirs, member=ANOTHER_MEMBER))
    add_all(work_list, proposed(theirs, 2, ANOTHER_DEPENDENCY))
    assert read(work_list) == (update(mine),)
    with pytest.raises(HoldUnreadError):
        read(work_list, ANOTHER_MEMBER)


def test_it_meets_the_protocol():
    def reads(reader: ReadsHeldUpdates):
        return reader.held_updates(MEMBER)

    class Empty:
        def works(self):
            return ()

        def entries(self, work):
            return ()

        def opening(self, work):
            return None

        def gists(self, gist, named=None):
            return {}

    assert reads(HeldUpdatesOnTheRecord(Empty())) == ()
