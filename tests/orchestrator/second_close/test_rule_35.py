"""Rule 35 and D-153: as for every close, the conveyor reads work closed a second time as closed
whatever the Warden's stop says. It has no act left for the stop to hold: it adds nothing and asks
no module."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch
from tests.orchestrator.second_close.conftest import ENDINGS, Ending


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
@pytest.mark.parametrize("how", ENDINGS)
def test_rule_35_with_the_stop_set_work_closed_again_is_read_as_closed(how, switch):
    ending = Ending(how)
    ending.stop()
    ending.close()
    flow = ending.flow
    flow.stop.script = lambda stage: switch
    flow.stop.asked = []
    kept = list(flow.record.kept)
    asked = len(ending.asked)
    assert flow.step().kind is StepKind.CLOSED
    assert flow.stop.asked == []
    assert flow.record.kept == kept
    assert len(ending.asked) == asked
