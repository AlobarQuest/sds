"""D-152 and D-154: the revert's deploy is an act, not a read. One still out at Watch and report
when the Warden closes the work is asked again like any other call, never dropped; once it's
answered, the step runs the stage, which reads nothing for ended work and adds its line, so no
running-commit read of the revert is asked."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_READ
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED


def test_a_deploy_out_when_the_work_is_closed_is_asked_again_not_dropped(close):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths, watching.deploys = [COMMIT], [PASSED, FAILED], [None]
    flow = watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.WAITING
    assert [placed.call.name for placed in watching.landlord.placed] == [REVERT_DEPLOY]
    flow.now = past_the_limit(watching)

    close(watching)

    assert watching.run().kind is StepKind.FINISHED
    assert [placed.call.name for placed in watching.landlord.placed] == [REVERT_DEPLOY] * 2
    assert all(entry.call.name != REVERT_READ for entry in watching.reads_asked())
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
