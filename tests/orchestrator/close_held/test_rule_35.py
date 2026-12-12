"""Rule 35, the Warden's close of held work inside the limit (HQ decision D-156): the Warden's stop
comes first. With it on, the steps after the close, before the lift and after it, run nothing, and
once it's clear and the hold is lifted, the work ends."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch


def steps_with_the_stop_on(watching, switch):
    flow = watching.flow
    kept = list(flow.record.kept)
    asked = list(watching.github.placed)
    flow.stop.script = lambda stage: switch
    assert [flow.step().kind for _ in range(2)] == [StepKind.HELD, StepKind.HELD]
    assert flow.record.kept == kept
    assert watching.github.placed == asked
    flow.stop.script = lambda stage: Switch.CLEAR


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_wardens_stop_on_closed_held_work_runs_nothing(closed_held, lift, switch):
    steps_with_the_stop_on(closed_held, switch)
    assert lift() == STORED
    steps_with_the_stop_on(closed_held, switch)
    assert closed_held.run().kind is StepKind.FINISHED
    assert len(closed_held.lines()) == 1
