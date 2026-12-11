"""Rule 35: the Warden's stop holds work closed or cancelled after Make, before its move to Watch
and report and before Watch and report's delete. Nothing is added and nothing is deleted while it
holds."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.ended_after_make.conftest import ended_at


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_35_the_wardens_stop_holds_the_move_and_its_lines(how):
    watching = ended_at(Stage.MAKE, how)
    flow = watching.flow
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED
    for _ in range(2):
        assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert flow.stop.asked[-1] is Stage.MAKE
    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.FINISHED


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_35_the_wardens_stop_holds_the_deletes(how):
    watching = ended_at(Stage.MAKE, how)
    flow = watching.flow
    assert flow.step().kind is StepKind.MOVED
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED
    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert watching.github.placed == []
    assert flow.stop.asked[-1] is Stage.WATCH_AND_REPORT
    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.FINISHED
    assert len(watching.github.placed) == 1
