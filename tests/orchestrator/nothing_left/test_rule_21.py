"""Rule 21: work never waits silently. A rebuilt round with nothing left to change ends at once,
with no wait for the client and no alert."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.nothing_left.conftest import DOORS, nothing_left_in

MOST_STEPS = 200


def steps_to_the_end(flow):
    """Every step to the finish, with the client accepting whatever waits."""
    steps = []
    while not steps or steps[-1].kind is not StepKind.FINISHED:
        assert len(steps) < MOST_STEPS
        steps.append(flow.step())
        if steps[-1].kind is StepKind.WAITING:
            flow.accept()
    return steps


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_21_no_step_raises_an_alert(flow, door):
    nothing_left_in(flow, door)
    assert not [step for step in steps_to_the_end(flow) if step.alert]


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_21_the_rebuilt_round_never_waits(flow, door):
    nothing_left_in(flow, door)
    for _ in range(MOST_STEPS):
        if (Stage.MAKE, 2) in flow.visits():
            break
        if flow.step().kind is StepKind.WAITING:
            flow.accept()
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    assert flow.run().kind is StepKind.FINISHED
