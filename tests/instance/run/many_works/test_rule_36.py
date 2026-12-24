"""Rule 36: a hold on a finished work holds until the Warden lifts it, for a record whose finished
works are kept in memory. It holds the update, and, while the default branch is behind, the member's
other releases; and a lift added to the finished work counts at the next read."""

from sds.orchestrator.beside_a_rollback import why_it_waits_for_a_rollback
from sds.orchestrator.entries import Moved, Outcome, StageLine
from sds.orchestrator.held_updates import HeldUpdate, HeldUpdatesOnTheRecord
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import LAST
from sds.record.samples import INSTANCE, NOON
from tests.orchestrator.held_updates.conftest import (
    DEPENDENCY,
    MEMBER,
    closed,
    held,
    held_update_work,
    lifted,
    requested,
)

HELD, WAITS = "held-a", "work-that-waits"
UPDATE = HeldUpdate(work=HELD, round=1, dependency=DEPENDENCY.name, new=DEPENDENCY.new)


def put_in_held_and_finished(record):
    """A dependency update rolled back and held, closed by the Warden, and finished since."""
    entries = [entry for entry in held_update_work(HELD) if entry != held(HELD)]
    at = {"work": HELD, "stage": LAST, "round": 1, "by": INSTANCE, "at": NOON}
    line = StageLine(**at, outcome=Outcome.NOTHING_NEEDED, line="nothing was needed")
    for entry in (*entries, Moved(**at), held(HELD), closed(HELD), line):
        record.add(entry)
    place = where_it_stands(HELD, record.entries(HELD))
    assert place is not None
    assert place.at_its_end


def test_rule_36_a_hold_on_a_finished_work_holds_its_update_until_the_lift(
    runner, record, elsewhere, reads
):
    put_in_held_and_finished(elsewhere)
    holds = HeldUpdatesOnTheRecord(record)
    for _ in range(2):
        runner.one_pass()
        reads.clear()
        assert holds.held_updates(MEMBER) == (
            HeldUpdate(work=HELD, round=1, dependency=DEPENDENCY.name, new=DEPENDENCY.new),
        )
        assert reads == []
    elsewhere.add(lifted(HELD))
    assert holds.held_updates(MEMBER) == ()
    assert reads == [HELD]


def test_rule_36_a_finished_work_whose_branch_is_behind_holds_back_a_release_until_the_lift(
    runner, record, elsewhere, reads
):
    put_in_held_and_finished(elsewhere)
    entries = (requested(WAITS),)
    for _ in range(2):
        runner.one_pass()
        reads.clear()
        why = why_it_waits_for_a_rollback(WAITS, entries, record)
        assert why is not None
        assert HELD in why
        assert reads == []
    elsewhere.add(lifted(HELD))
    assert why_it_waits_for_a_rollback(WAITS, entries, record) is None
