"""Rule 28, the Warden's lift of held work: the lift and the line after
it are new entries. The `Held` entry, the close, and everything before the lift stay
in the record as they were."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed, Held


def test_rule_28_the_held_and_closed_entries_stay_after_the_lift_and_the_ended_run(
    closed_held, flow, lift
):
    before = list(flow.record.kept)
    [hold] = flow.of(Held)
    [closed] = flow.of(Closed)
    assert lift() == STORED
    closed_held.run()
    assert flow.record.kept[: len(before)] == before
    assert flow.of(Held) == [hold]
    assert flow.of(Closed) == [closed]
