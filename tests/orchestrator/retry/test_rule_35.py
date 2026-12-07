"""Rule 35, for retried work: the Warden's stop outranks the retry. With the stop set, the conveyor
holds retried work and runs nothing, as it holds stuck work."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_stop_set_retried_work_is_held(flow, stuck, retry, switch):
    stuck()
    assert retry() == STORED
    flow.stop.script = lambda stage: switch
    before = list(flow.record.kept)
    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == before
    assert len(flow.stages[Stage.RELEASE].given) == 0


def test_rule_35_the_stop_is_asked_before_retried_work_runs(flow, stuck, retry):
    stuck()
    retry()
    flow.stop.asked = []
    flow.step()
    assert flow.stop.asked[0] is Stage.RELEASE
