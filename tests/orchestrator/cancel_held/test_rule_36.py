"""Rule 36, the client's cancel from the hold (HQ decision D-156): held work the client cancelled is
never tried again. After the Warden's lift, it ends at Watch and report, with no move back to Decide
and no new round."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.cancel_held.conftest import moves_after


def test_rule_36_a_cancel_from_the_hold_never_goes_back_to_decide_or_round_again(
    cancelled_held, flow, lift
):
    kept = len(flow.record.kept)
    assert lift() == STORED
    assert cancelled_held.run().kind is StepKind.FINISHED
    assert [(move.stage, move.round) for move in moves_after(flow, kept)] == []
