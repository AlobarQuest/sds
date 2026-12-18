"""Rule 25 and D-148: for work closed or cancelled after Make, Watch and report's delete is
recorded, naming the one round branch it may delete, before the GitHub module is asked."""

import pytest

from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import ended_at


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_25_the_delete_says_what_it_will_delete_before_the_module_is_asked(how):
    watching = ended_at(Stage.VERIFY, how)
    flow = watching.flow
    assert flow.step().kind is StepKind.MOVED
    assert flow.step().kind is StepKind.RAN
    [called] = watching.calls()
    assert isinstance(called.call, ModuleCall)
    branch = round_branch(flow.work_name(), 1)
    assert (called.call.may_act_on, called.call.may_delete) == ((branch,), (branch,))
    assert watching.github.placed == []
    assert flow.step().kind is StepKind.REPLIED
    [asked] = watching.github.placed
    assert asked.call == called.call
