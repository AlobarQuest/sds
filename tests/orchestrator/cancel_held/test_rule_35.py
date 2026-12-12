"""Rule 35, the client's cancel from the hold (HQ decision D-156): the Warden's stop comes first.
With it on, the steps after the cancel run nothing, and once it's clear, the work ends."""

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
def test_rule_35_with_the_wardens_stop_on_lifted_cancelled_held_work_runs_nothing(
    cancelled_held, lift, switch
):
    assert lift() == STORED
    steps_with_the_stop_on(cancelled_held, switch)
    assert cancelled_held.run().kind is StepKind.FINISHED
    assert len(cancelled_held.lines()) == 1


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_wardens_stop_on_work_cancelled_after_the_lift_runs_nothing(
    at_make_again, cancel, switch
):
    assert cancel() == STORED
    steps_with_the_stop_on(at_make_again, switch)
    assert at_make_again.run().kind is StepKind.FINISHED
