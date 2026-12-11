"""Rule 35 and D-153: the Warden's stop outranks the retry of a stop on ended work. With the stop
set, the conveyor holds the work, adds nothing, and asks no module."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.retry_after_the_end.conftest import Stopping


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_35_with_the_stop_set_the_rerun_is_held(how, switch):
    stopping = Stopping(how)
    stopping.stop()
    assert stopping.retry() == STORED
    flow = stopping.flow
    flow.stop.script = lambda stage: switch
    kept = list(flow.record.kept)
    asked = len(stopping.asked)
    flow.stop.asked = []
    assert flow.step().kind is StepKind.HELD
    assert flow.stop.asked == [Stage.WATCH_AND_REPORT]
    assert flow.record.kept == kept
    assert len(stopping.asked) == asked
    flow.stop.script = lambda stage: Switch.CLEAR
    assert stopping.watching.run().kind is StepKind.FINISHED
