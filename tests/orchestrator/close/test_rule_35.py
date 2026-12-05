"""Rule 35, for closed work: the conveyor reads it as closed whatever the Warden's stop says, as it
reads cancelled work as cancelled. Closed work has no act left for the stop to hold."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch
from tests.orchestrator.close.conftest import closed


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_stop_set_closed_work_is_still_read_as_closed(flow, came, switch):
    flow.record.add(closed(flow))
    flow.stop.script = lambda stage: switch
    before = list(flow.record.kept)
    assert flow.step().kind is StepKind.CLOSED
    assert flow.record.kept == before


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_closed_work_is_answered_as_cancelled_work_is(flow, came, switch):
    """The same order as a cancel: the end of the work is read before the stop is asked."""
    flow.record.add(closed(flow))
    flow.stop.script = lambda stage: switch
    flow.stop.asked = []
    flow.step()
    assert flow.stop.asked == []
