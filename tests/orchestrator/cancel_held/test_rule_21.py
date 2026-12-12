"""Rule 21, the client's cancel from the hold (HQ decision D-156): a cancel sent twice writes one
`Cancelled`, and the second is refused as already cancelled; steps run again after the cancel
write nothing new while the work is held."""

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Held
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedCancelledError


def test_rule_21_a_cancel_of_held_work_sent_twice_writes_one_cancelled(held, flow, cancel):
    assert cancel() == STORED
    kept = list(flow.record.kept)
    again = cancel()
    assert again.reason == f"{Refusal.CANT_CANCEL.value}: {CantCancel.CANCELLED.value}"
    assert flow.record.kept == kept
    assert len(flow.of(Cancelled)) == 1


def test_rule_21_steps_run_again_after_the_cancel_write_nothing_while_held(cancelled_held, flow):
    kept = list(flow.record.kept)
    asked = list(cancelled_held.github.placed)
    steps = [flow.step() for _ in range(3)]
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept
    assert cancelled_held.github.placed == asked


def test_rule_21_a_cancel_after_the_lift_before_the_move_is_taken_when_sent_again_at_make(
    held, flow, lift, cancel
):
    """The record refuses a cancel at Watch and report once the hold is lifted, so the answer is
    couldn't check and nothing is added; sent again once the work stands at Make, it's taken."""
    assert lift() == STORED
    kept = list(flow.record.kept)
    early = cancel()
    assert early.taken is Taken.COULDNT_CHECK
    assert RefusedCancelledError.__name__ in early.reason
    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.MOVED
    assert cancel() == STORED
    [cancelled] = flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.MAKE, 2)
