"""Rule 21 and D-149 on the conveyor: for an app Release deployed, Watch and report's read waits the
set time from the work's arrival there. Before then, a step places no read, adds nothing, and isn't
an alert, and the work is under its limit. After it, the read is asked. The merged commit gives the
done line. Another commit, or couldn't check after the tries, leaves the work waiting at Watch and
report, past its time limit as an alert. Each step can be run again without harm, held work's
too."""

from datetime import timedelta

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import READ_WAITS, StageRaisedError, StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTHY
from tests.orchestrator.watch_and_report.conftest import COMMIT, OTHER, WAIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def to_the_read(reads=(), wait=WAIT):
    """Deployed work at Watch and report, its round branch deleted, before the read."""
    watching = Watching(deployed=True, wait=wait)
    watching.reads = list(reads)
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    return watching


def limit(watching):
    return watching.flow.limits.of(Stage.WATCH_AND_REPORT)


def test_rule_21_the_branch_delete_doesnt_wait():
    watching = Watching(deployed=True, wait=WAIT)
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    [called] = watching.calls()
    assert isinstance(called.call, ModuleCall)
    assert called.call.may_delete != ()


def test_rule_21_before_the_wait_is_over_no_read_is_made_and_no_alert():
    watching = to_the_read([COMMIT])
    flow = watching.flow
    kept = list(flow.record.kept)
    flow.now = watching.arrival() + timedelta(seconds=WAIT - 1)
    for _ in range(2):
        step = flow.step()
        assert (step.kind, step.reason, step.alert) == (StepKind.WAITING, READ_WAITS, False)
    assert flow.record.kept == kept
    assert watching.reads_asked() == []
    assert flow.orchestrator.past_limit(flow.work, flow.now) is None


def test_rule_21_once_the_wait_is_over_the_read_is_asked_and_the_merged_commit_is_done():
    watching = to_the_read([COMMIT])
    flow = watching.flow
    flow.now = watching.arrival() + timedelta(seconds=WAIT)
    assert flow.step().kind is StepKind.RAN
    assert len(watching.reads_asked()) == 1
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert len(watching.healths_asked()) == 1
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    assert line.line.endswith(f"the app still reports the merged commit {COMMIT}; {HEALTHY}")
    assert flow.step().kind is StepKind.FINISHED
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit(watching) * 2) is None


def test_rule_21_a_wait_of_zero_reads_at_once():
    watching = to_the_read([COMMIT], wait=0)
    assert watching.flow.step().kind is StepKind.RAN
    assert len(watching.reads_asked()) == 1


def test_rule_21_another_commit_keeps_the_work_at_watch_and_report_and_past_its_limit_alerts():
    watching = to_the_read([OTHER] * 3)
    flow = watching.flow
    flow.now = watching.arrival() + timedelta(seconds=WAIT)
    for _ in range(3):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert len(watching.reads_asked()) == 4
    assert watching.lines() == []
    assert flow.step().kind is StepKind.WAITING
    assert flow.visits()[-1][0] is Stage.WATCH_AND_REPORT
    assert flow.orchestrator.past_limit(flow.work, watching.arrival() + limit(watching)) is None
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit(watching) + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_rule_21_couldnt_check_after_the_tries_raises_by_name_and_past_its_limit_alerts():
    watching = to_the_read([None] * TRIES)
    flow = watching.flow
    flow.now = watching.arrival() + timedelta(seconds=WAIT)
    for _ in range(TRIES):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)
    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is CouldntCheckError
    assert flow.record.kept == kept
    assert watching.lines() == []
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit(watching) + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


def test_rule_21_a_step_run_twice_on_held_work_gives_the_same_held_step_and_asks_nothing():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, REVERT_COMMIT], [PASSED, FAILED]
    flow = watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    kept = list(flow.record.kept)
    stations = (watching.github, watching.running, watching.healthy, watching.landlord)
    placed = [len(each.placed) for each in stations]

    first, again = flow.step(), flow.step()

    assert first == again
    assert (first.kind, first.alert) == (StepKind.CHANGE_HELD, True)
    assert flow.record.kept == kept
    assert [len(each.placed) for each in stations] == placed
