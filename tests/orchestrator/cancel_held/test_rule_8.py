"""Rule 8, the client's cancel from the hold (HQ decision D-156): held work a house rule approved
isn't the client's to cancel, before the Warden's lift and once the work stands at Make again. In
between, the lift has ended every client's say there, so the cancel is refused as the hold lifted
first."""

import pytest

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.kind_of_work import Approval

HOUSE_RULE = f"{Refusal.CANT_CANCEL.value}: {CantCancel.A_HOUSE_RULE.value}"
HOLD_LIFTED = f"{Refusal.CANT_CANCEL.value}: {CantCancel.HOLD_LIFTED.value}"


@pytest.mark.parametrize("approved_by", [Approval.A_HOUSE_RULE])
def test_rule_8_held_work_a_house_rule_approved_is_refused_before_the_lift(flow, cancel):
    assert cancel().reason == HOUSE_RULE
    assert flow.of(Cancelled) == []


@pytest.mark.parametrize("approved_by", [Approval.A_HOUSE_RULE])
def test_rule_8_held_work_a_house_rule_approved_is_refused_after_the_lift(flow, lift, cancel):
    assert lift() == STORED
    assert cancel().reason == HOLD_LIFTED
    assert flow.step().kind is StepKind.MOVED
    assert cancel().reason == HOUSE_RULE
    assert flow.of(Cancelled) == []
