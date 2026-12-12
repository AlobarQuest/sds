"""Rule 36: a rolled-back change is held, and its update with it, until the Warden lifts the hold
at its round (D-156). A close or a cancel isn't a lift."""

from sds.orchestrator.held_updates import HeldUpdate, HeldUpdatesOnTheRecord, held_updates_of
from tests.orchestrator.held_updates.conftest import (
    DEPENDENCY,
    MEMBER,
    a_work,
    add_all,
    cancelled,
    closed,
    held,
    held_update_work,
    lifted,
)


def update(work, round=1):
    return HeldUpdate(work=work, round=round, dependency=DEPENDENCY.name, new=DEPENDENCY.new)


def test_rule_36_a_hold_stands_until_a_lift_at_its_round():
    work = a_work()
    entries = held_update_work(work)
    assert held_updates_of(work, entries) == (update(work),)
    assert held_updates_of(work, (*entries, lifted(work))) == ()


def test_rule_36_a_lift_of_round_1_doesnt_lift_a_round_2_hold():
    work = a_work()
    entries = (*held_update_work(work), lifted(work), held(work, round=2), lifted(work, round=1))
    assert held_updates_of(work, entries) == (update(work, round=2),)


def test_rule_36_a_lift_of_round_2_doesnt_lift_a_round_1_hold():
    work = a_work()
    entries = (*held_update_work(work), held(work, round=2), lifted(work, round=2))
    assert held_updates_of(work, entries) == (update(work),)


def test_rule_36_closed_held_work_still_gives_its_update():
    work = a_work()
    entries = (*held_update_work(work), closed(work))
    assert held_updates_of(work, entries) == (update(work),)


def test_rule_36_cancelled_held_work_still_gives_its_update():
    work = a_work()
    requested, proposed, hold = held_update_work(work)
    entries = (requested, proposed, cancelled(work), hold)
    assert held_updates_of(work, entries) == (update(work),)


def test_rule_36_the_members_read_gives_closed_and_cancelled_held_work(work_list):
    closed_work, cancelled_work, lifted_work = a_work(), a_work(), a_work()
    add_all(work_list, *held_update_work(closed_work), closed(closed_work))
    add_all(work_list, *held_update_work(cancelled_work), cancelled(cancelled_work))
    add_all(work_list, *held_update_work(lifted_work), lifted(lifted_work))
    read = HeldUpdatesOnTheRecord(work_list).held_updates(MEMBER)
    assert set(read) == {update(closed_work), update(cancelled_work)}
