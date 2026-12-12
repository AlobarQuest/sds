"""D-152 and D-154: a rollback still out at Watch and report when the Warden closes the work is a
write, not a read, so it isn't dropped: the step asks it again. Then the stage, which reads nothing
for ended work, adds its line, and asks no rollback of its own."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED


def test_a_rollback_out_when_the_work_is_closed_is_asked_again_then_the_line_is_added(close):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT]
    watching.healths = [PASSED, FAILED]
    watching.reverts = [None]
    flow = watching.run_to_watch_and_report()
    for _ in range(3):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    assert len(watching.github.placed) == 3
    flow.now = past_the_limit(watching)

    close(watching)

    assert watching.run().kind is StepKind.FINISHED
    assert len(watching.github.placed) == 4
    assert len(watching.reverts_asked()) == 1
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    assert "health" not in line.line
