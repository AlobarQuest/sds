"""Rule 28, the Warden's lift: the lift and the move after it are new entries. The `Held` entry,
and everything before the lift, stays in the record as it was."""

from sds.orchestrator.entries import Held
from tests.orchestrator.lift.conftest import place_of


def test_rule_28_the_held_entry_stays_after_the_lift_and_the_move(flow, lift):
    before = list(flow.record.kept)
    [hold] = flow.of(Held)
    lift()
    flow.step()
    assert flow.record.kept[: len(before)] == before
    assert flow.of(Held) == [hold]
    assert place_of(flow).held is None
