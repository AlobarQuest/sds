"""Rule 36, the Warden's close of held work inside the limit (HQ decision D-156): closed held work
is never tried again. After the Warden's lift, it ends at Watch and report, with no new round."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.close_held.conftest import moves_after


def test_rule_36_closed_held_work_never_goes_round_again_after_the_lift(closed_held, flow, lift):
    kept = len(flow.record.kept)
    assert lift() == STORED
    assert closed_held.run().kind is StepKind.FINISHED
    assert moves_after(flow, kept) == []
