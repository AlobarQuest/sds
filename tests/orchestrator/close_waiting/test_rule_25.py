"""Rule 25 and D-152: after the Warden's close at Watch and report, each round branch's delete is
recorded, naming the one branch it may delete, before the GitHub module is asked; a branch whose
head isn't SDS's commit is left, and the line names it with its head."""

from sds.intake.answers import STORED
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from tests.orchestrator.close_waiting.test_rule_35 import stopped_at_watch_and_report
from tests.orchestrator.watch_and_report.conftest import COMMIT, OTHER


def test_rule_25_after_the_close_the_delete_says_what_it_will_delete_before_it_does(close):
    watching = stopped_at_watch_and_report()
    flow = watching.flow
    branch = round_branch(flow.work_name(), 1)
    watching.deletes[branch] = (BranchDelete.LEFT, OTHER)
    assert close(watching) == STORED
    assert flow.step().kind is StepKind.RAN
    [called] = watching.calls()
    assert isinstance(called.call, ModuleCall)
    assert (called.call.may_act_on, called.call.may_delete) == ((branch,), (branch,))
    assert watching.github.placed == []
    assert watching.run().kind is StepKind.FINISHED
    [asked] = watching.github.placed
    assert asked.call == called.call
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    assert line.line == (
        f"the round branch {branch} was left, since its head is {OTHER}, not SDS's commit {COMMIT}"
    )
