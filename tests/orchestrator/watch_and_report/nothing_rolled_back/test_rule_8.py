"""Rule 8 and D-156 for work held with nothing rolled back: the client may cancel it from the hold
when it's theirs to cancel, and work a house rule approved isn't, so its cancel is refused and the
work stays held."""

import pytest

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.kind_of_work import Approval
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.nothing_rolled_back.conftest import cancel, held_as_is

HOUSE_RULE = f"{Refusal.CANT_CANCEL.value}: {CantCancel.A_HOUSE_RULE.value}"


@pytest.mark.parametrize("approval", [None, Approval.THE_CLIENT, Approval.A_DIRECTIVE])
def test_rule_8_the_clients_work_is_cancelled_from_the_hold(approval):
    watching = held_as_is(approval=approval)

    assert cancel(watching) == STORED

    [cancelled] = watching.flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.WATCH_AND_REPORT, 1)
    assert watching.flow.step().kind is StepKind.CHANGE_HELD


def test_rule_8_work_a_house_rule_approved_isnt_the_clients_to_cancel():
    watching = held_as_is(approval=Approval.A_HOUSE_RULE)

    assert cancel(watching).reason == HOUSE_RULE

    assert watching.flow.of(Cancelled) == []
    assert watching.flow.step().kind is StepKind.CHANGE_HELD
