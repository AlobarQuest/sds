"""Rule 28, the client's cancel from the hold (HQ decision D-156): the `Held`, the `Cancelled`, and
the Warden's `Lifted` all stay, and nothing kept before an act is changed or removed by it."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Cancelled, Held, Lifted


def test_rule_28_the_held_the_cancelled_and_the_lifted_all_stay(held, flow, cancel, lift):
    [hold] = flow.of(Held)
    kept = list(flow.record.kept)
    assert cancel() == STORED
    [cancelled] = flow.of(Cancelled)
    assert flow.record.kept[: len(kept)] == kept
    kept = list(flow.record.kept)
    assert lift() == STORED
    [lifted] = flow.of(Lifted)
    held.run()
    assert flow.record.kept[: len(kept)] == kept
    assert flow.of(Held) == [hold]
    assert flow.of(Cancelled) == [cancelled]
    assert flow.of(Lifted) == [lifted]
