"""D-152 and D-154: a health read still out at Watch and report when the Warden closes the work
isn't asked again. The step runs the stage, which reads nothing for ended work and adds its line."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from tests.orchestrator.close_waiting.conftest import past_the_limit
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching


def test_a_health_read_out_when_the_work_is_closed_is_dropped(close):
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    watching.healths = [None]
    flow = watching.run_to_watch_and_report()
    for _ in range(2):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    asked = list(watching.healthy.placed)
    flow.now = past_the_limit(watching)

    close(watching)

    assert watching.run().kind is StepKind.FINISHED
    assert watching.healthy.placed == asked
    assert len(watching.healths_asked()) == 1
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    assert "health" not in line.line
