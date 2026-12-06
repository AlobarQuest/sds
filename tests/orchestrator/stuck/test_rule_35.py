"""Rule 35, for stuck work: the Warden's stop outranks it."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_stuck_work(flow, stuck, switch):
    stuck()
    flow.stop.script = lambda stage: switch
    assert flow.step().kind is StepKind.HELD


def test_rule_35_the_stop_is_asked_before_the_work_is_answered(flow, stuck):
    stuck()
    flow.stop.asked = []
    assert flow.step().kind is StepKind.STUCK
    assert flow.stop.asked == [Stage.RELEASE]
