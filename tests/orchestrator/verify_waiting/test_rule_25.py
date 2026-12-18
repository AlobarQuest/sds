"""Rule 25 and D-148 for the Warden's close of work waiting at Verify: the close takes the work to
Watch and report, whose delete of the round branch is recorded, naming the one branch it may
delete, before the GitHub module is asked; and the close is Verify's account (D-151)."""

from sds.intake.answers import STORED
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.verify_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import Watching


def test_rule_25_after_the_close_at_verify_the_delete_names_its_branch_before_it_deletes(
    checker, token
):
    watching = Watching()
    flow = watching.flow
    watching.run_to(Stage.VERIFY)
    flow.now = past_the_limit(flow)
    arrived = CloseArrival(flow.work, token, flow.now)
    assert close_the_work(flow.record, checker, arrived, limits=flow.limits) == STORED
    [closed] = flow.of(Closed)
    assert closed.stage is Stage.VERIFY
    assert closed.account is not None
    assert closed.account.startswith("Verify had the candidate")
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
    assert not any(line.stage is Stage.VERIFY for line in flow.of(StageLine) if line.round == 1)
