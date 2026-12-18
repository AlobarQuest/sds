"""Rule 25 on the conveyor: Watch and report's delete is recorded, naming the one round branch it
may delete, before the GitHub module is asked, and the module deletes only that branch."""

from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.watch_and_report.conftest import Watching


def test_rule_25_the_delete_says_what_it_will_delete_before_the_module_is_asked():
    watching = Watching()
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    [called] = watching.calls()
    assert isinstance(called.call, ModuleCall)
    branch = round_branch(flow.work_name(), 1)
    assert (called.call.may_act_on, called.call.may_delete) == ((branch,), (branch,))
    assert watching.github.placed == []
    assert flow.step().kind is StepKind.REPLIED
    [asked] = watching.github.placed
    assert asked.call == called.call
