"""Rule 35, the Warden's lift of held work: the Warden's stop comes
first. With it on, lifted ended work runs nothing, and once it's clear, Watch and report runs as
ended work."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_wardens_stop_on_lifted_ended_work_runs_nothing(
    closed_held, flow, lift, switch
):
    lift()
    kept = list(flow.record.kept)
    asked = list(closed_held.github.placed)
    flow.stop.script = lambda stage: switch
    assert [flow.step().kind for _ in range(2)] == [StepKind.HELD, StepKind.HELD]
    assert flow.record.kept == kept
    assert closed_held.github.placed == asked

    flow.stop.script = lambda stage: Switch.CLEAR
    assert closed_held.run().kind is StepKind.FINISHED
    assert len(closed_held.lines()) == 1
