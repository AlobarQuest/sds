"""Rule 35 and D-150: the Warden's stop holds the deletes of work stopped at Watch and report and
then closed, and once it's clear, the work's round branch is deleted, nothing is read again, and
the work is finished."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Stopped
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.ended_after_make.conftest import deleted
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching


def stopped_at_watch_and_report():
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    flow = watching.run_to_watch_and_report()
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="made up",
        )
    )
    assert flow.step().kind is StepKind.STOPPED
    return watching


def test_rule_35_the_wardens_stop_holds_the_deletes_of_stopped_work_closed_at_watch_and_report(
    close,
):
    watching = stopped_at_watch_and_report()
    flow = watching.flow
    asked = list(watching.running.placed)
    assert close(watching) == STORED
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED
    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert watching.github.placed == []
    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(flow))
    assert watching.reads_asked() == []
    assert watching.running.placed == asked
