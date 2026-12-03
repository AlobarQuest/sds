"""Rule 5, for work that came to the Warden: the work never moves back, and nothing here moves it
on to Decide."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.came_to_the_warden.conftest import came_to_the_warden


@pytest.mark.parametrize("outcome", Outcome)
def test_rule_5_the_work_never_goes_on_to_decide(flow, came, outcome):
    flow.stages[Stage.PROPOSE].always(outcome)
    came()
    for _ in range(5):
        assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    assert flow.visits() == [(Stage.INTAKE, 1), (Stage.PROPOSE, 1)]


@pytest.mark.parametrize("stage", [Stage.DECIDE, Stage.MAKE])
def test_rule_5_an_entry_added_after_the_work_left_propose_doesnt_bring_it_back(flow, stage):
    flow.run_to(stage)
    flow.record.add(came_to_the_warden(flow))
    flow.run_accepted()
    stages = [visited for visited, _ in flow.visits()]
    assert stages.count(Stage.PROPOSE) == 1
    assert stages[-1] is Stage.WATCH_AND_REPORT
