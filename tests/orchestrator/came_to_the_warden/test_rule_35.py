"""Rule 35, for work that came to the Warden: the Warden's stop still outranks it."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_work_that_came_to_the_warden(flow, came, switch):
    came()
    flow.stop.script = lambda stage: switch
    assert flow.step().kind is StepKind.HELD


def test_rule_35_the_stop_is_asked_before_the_work_is_answered(flow, came):
    came()
    flow.stop.asked = []
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    assert flow.stop.asked == [Stage.PROPOSE]
