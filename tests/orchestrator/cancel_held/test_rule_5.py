"""Rules 5 and 36, the client's cancel from the hold (HQ decision D-156): once the retry's Release
starts, a cancel is refused as Release started; and a cancel never sends the work back to Decide or
round again."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel_held.conftest import moves_after

RELEASE_STARTED = f"{Refusal.CANT_CANCEL.value}: {CantCancel.RELEASE_STARTED.value}"


def test_rule_5_once_the_retrys_release_starts_the_cancel_is_refused(at_make_again, flow, cancel):
    at_make_again.run_to(Stage.RELEASE)
    assert flow.visits()[-1] == (Stage.RELEASE, 2)
    kept = list(flow.record.kept)
    assert cancel().reason == RELEASE_STARTED
    assert flow.record.kept == kept
    assert flow.of(Cancelled) == []


def test_rule_36_a_cancel_from_the_hold_never_goes_back_to_decide_or_round_again(
    cancelled_held, flow, lift
):
    kept = len(flow.record.kept)
    assert lift() == STORED
    assert cancelled_held.run().kind is StepKind.FINISHED
    assert [(move.stage, move.round) for move in moves_after(flow, kept)] == []


def test_rule_5_a_cancel_after_the_lift_never_goes_back_to_decide_or_round_again(
    at_make_again, flow, cancel
):
    kept = len(flow.record.kept)
    assert cancel() == STORED
    assert at_make_again.run().kind is StepKind.FINISHED
    moves = [(move.stage, move.round) for move in moves_after(flow, kept)]
    assert moves == [(Stage.WATCH_AND_REPORT, 2)]
