"""Rule 35 at Decide: the Warden's stop outranks work that waits for the client, and the client's
answer doesn't move it while the stop holds."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import StageLine
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch

STOPS = [switch for switch in Switch if switch is not Switch.CLEAR]


@pytest.mark.parametrize("switch", STOPS)
def test_rule_35_the_stop_holds_work_that_waits_for_the_client(flow, deciding, switch):
    deciding.to_decide()
    flow.step()
    asked = len(flow.person.placed)
    flow.stop.script = lambda stage: switch
    deciding.answer()
    whole = list(flow.record.kept)
    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == whole
    assert len(flow.person.placed) == asked
    assert [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE] == []
