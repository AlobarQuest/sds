"""The pure part: one work's entries give that work's standing held updates."""

import pytest

from sds.orchestrator.held_updates import (
    HeldUpdate,
    HoldUnread,
    HoldUnreadError,
    held_updates_of,
)
from sds.propose.dependency import Dependency
from tests.orchestrator.held_updates.conftest import (
    ANOTHER_DEPENDENCY,
    DEPENDENCY,
    a_work,
    happened,
    held,
    held_update_work,
    lifted,
    proposed,
    requested,
)


def update(work, round=1, dependency=DEPENDENCY):
    return HeldUpdate(work=work, round=round, dependency=dependency.name, new=dependency.new)


def test_held_work_with_no_proposal_version_gives_nothing():
    work = a_work()
    assert held_updates_of(work, (requested(work), held(work))) == ()


def test_held_work_whose_proposal_version_has_no_dependency_gives_nothing():
    work = a_work()
    entries = (requested(work), proposed(work, dependency=None), held(work))
    assert held_updates_of(work, entries) == ()


def test_a_dependency_update_with_no_hold_gives_nothing():
    work = a_work()
    assert held_updates_of(work, (requested(work), proposed(work))) == ()


def test_no_entries_give_nothing():
    assert held_updates_of(a_work(), ()) == ()


def test_one_hold_gives_its_update():
    work = a_work()
    assert held_updates_of(work, held_update_work(work)) == (update(work),)


def test_work_that_came_in_because_something_happened_gives_its_update():
    work = a_work()
    entries = (happened(work), proposed(work), held(work))
    assert held_updates_of(work, entries) == (update(work),)


def test_holds_in_two_rounds_give_one_update_each_in_round_order():
    work = a_work()
    entries = (*held_update_work(work), held(work, round=3), held(work, round=2))
    assert held_updates_of(work, entries) == tuple(update(work, round) for round in (1, 2, 3))


def test_versions_that_name_the_same_update_give_it_once():
    work = a_work()
    entries = (*held_update_work(work), proposed(work, 2), proposed(work, 3, dependency=None))
    assert held_updates_of(work, entries) == (update(work),)


def test_versions_that_name_two_dependencies_raise():
    work = a_work()
    entries = (*held_update_work(work), proposed(work, 2, ANOTHER_DEPENDENCY))
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, entries)
    assert raised.value.case is HoldUnread.MORE_THAN_ONE_UPDATE


def test_versions_that_name_two_new_versions_of_one_dependency_raise():
    work = a_work()
    later = Dependency(name=DEPENDENCY.name, old=DEPENDENCY.old, new="5.0.0-qx")
    entries = (*held_update_work(work), proposed(work, 2, later))
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, entries)
    assert raised.value.case is HoldUnread.MORE_THAN_ONE_UPDATE


def test_versions_that_differ_only_in_the_old_version_give_one_update():
    work = a_work()
    other_old = Dependency(name=DEPENDENCY.name, old="3.0.0-qx", new=DEPENDENCY.new)
    entries = (*held_update_work(work), proposed(work, 2, other_old))
    assert held_updates_of(work, entries) == (update(work),)


def test_two_updates_on_work_not_held_give_nothing():
    work = a_work()
    entries = (requested(work), proposed(work), proposed(work, 2, ANOTHER_DEPENDENCY))
    assert held_updates_of(work, entries) == ()


def test_held_work_with_no_first_entry_raises():
    work = a_work()
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, (proposed(work), held(work)))
    assert (raised.value.case, raised.value.round) == (HoldUnread.NO_MEMBER, 1)


def test_held_work_with_two_first_entries_raises():
    work = a_work()
    entries = (requested(work), happened(work), proposed(work), held(work))
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, entries)
    assert raised.value.case is HoldUnread.NO_MEMBER


def test_lifted_work_with_no_first_entry_gives_nothing():
    work = a_work()
    assert held_updates_of(work, (proposed(work), held(work), lifted(work))) == ()


def test_entries_of_another_work_are_refused():
    work = a_work()
    with pytest.raises(ValueError):
        held_updates_of(work, held_update_work(a_work()))
