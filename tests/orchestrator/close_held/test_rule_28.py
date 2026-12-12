"""Rule 28, the Warden's close of held work inside the limit (HQ decision D-156): the `Held`, the
`Closed`, and the Warden's `Lifted` all stay, and nothing kept before an act is changed or removed
by it."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed, Held, Lifted


def test_rule_28_the_held_the_closed_and_the_lifted_all_stay(held, flow, close, lift):
    [hold] = flow.of(Held)
    kept = list(flow.record.kept)
    assert close() == STORED
    [closed] = flow.of(Closed)
    assert flow.record.kept[: len(kept)] == kept
    kept = list(flow.record.kept)
    assert lift() == STORED
    [lifted] = flow.of(Lifted)
    held.run()
    assert flow.record.kept[: len(kept)] == kept
    assert flow.of(Held) == [hold]
    assert flow.of(Closed) == [closed]
    assert flow.of(Lifted) == [lifted]
