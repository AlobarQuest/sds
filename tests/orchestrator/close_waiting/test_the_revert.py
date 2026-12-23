"""D-152 and D-154: the revert's own call, still out at Watch and report when the Warden closes the
work, isn't dropped: once the hold is lifted, the step asks it again, and it writes nothing but
SDS's branch. With its reply, the stage names that branch and deletes it, and asks nothing more of
the rollback, so the default branch isn't moved."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Lifted
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import CHECKS, PUT
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import Watching, ended_line


def test_a_revert_out_when_the_work_is_closed_is_asked_again_and_its_branch_deleted(close):
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.reverts = [None]
    flow = watching.flow
    assert watching.rolls_back().kind is StepKind.WAITING
    flow.now = past_the_limit(watching)

    close(watching)
    assert watching.run().kind is StepKind.CHANGE_HELD
    flow.record.add(
        Lifted(work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.warden, at=flow.now)
    )

    assert watching.run().kind is StepKind.FINISHED
    assert len(watching.reverts_asked()) == 1
    asked = {entry.call.name for entry in watching.calls()}
    assert not asked & {CHECKS, PUT}
    [line] = watching.lines()
    assert line.line == ended_line(flow)
