"""D-154 on the conveyor: for an app Release deployed, Watch and report's health read is placed
after the running-commit read confirms the merged commit, with no wait of its own. Passed reaches
the done line; failed raises by name, adds nothing, and leaves the work waiting at Watch and report
past its limit as an alert."""

from datetime import timedelta

import pytest

from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import HEALTH, HEALTHY, HealthFailedError
from tests.orchestrator.watch_and_report.conftest import COMMIT, WAIT, Watching
from tests.watch_and_report.conftest import FAILED


def test_the_health_read_is_answered_and_the_work_reaches_the_done_line():
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]

    assert watching.run().kind is StepKind.FINISHED

    [read] = watching.reads_asked()
    [health] = watching.healths_asked()
    assert health.call.name == HEALTH
    assert watching.calls().index(read) < watching.calls().index(health)
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    assert line.line.endswith(f"the app still reports the merged commit {COMMIT}; {HEALTHY}")


def test_the_health_read_has_no_wait_of_its_own():
    watching = Watching(deployed=True, wait=WAIT)
    watching.reads = [COMMIT]
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    flow.now = watching.arrival() + timedelta(seconds=WAIT)
    for kind in (StepKind.RAN, StepKind.REPLIED, StepKind.RAN):
        assert flow.step().kind is kind

    assert len(watching.healths_asked()) == 1


def test_a_failed_health_read_raises_adds_nothing_and_alerts_past_the_limit():
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    watching.healths = [FAILED]
    flow = watching.run_to_watch_and_report()
    for _ in range(3):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)

    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is HealthFailedError
        assert raised.value.__cause__.failing_before is None

    assert flow.record.kept == kept
    assert watching.lines() == []
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT
