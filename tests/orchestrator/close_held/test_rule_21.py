"""Rule 21, the Warden's close of held work inside the limit (HQ decision D-156): a close sent twice
writes one `Closed`, and the second is refused as closed; steps run again after the close write
nothing new while the work is held."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Held


def test_rule_21_a_close_of_held_work_sent_twice_writes_one_closed(held, flow, close):
    assert close() == STORED
    kept = list(flow.record.kept)
    again = close()
    assert again.reason == f"{Refusal.CANT_CLOSE.value}: {CantClose.CLOSED.value}"
    assert flow.record.kept == kept
    assert len(flow.of(Closed)) == 1


def test_rule_21_steps_run_again_after_the_close_write_nothing_while_held(closed_held, flow):
    kept = list(flow.record.kept)
    asked = list(closed_held.github.placed)
    steps = [flow.step() for _ in range(3)]
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept
    assert closed_held.github.placed == asked
