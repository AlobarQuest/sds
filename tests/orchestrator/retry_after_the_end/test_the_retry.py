"""D-153: the Warden's retry of work closed or cancelled, and stopped at Watch and report, lifts the
stop, and the stage runs again. Every other retry of stopped work is refused as before, and a retry
after any other stop still has no effect."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken, refused
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Retried, Stopped
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED, Spy
from tests.orchestrator.ended_after_make.conftest import deleted
from tests.orchestrator.retry_after_the_end.conftest import Stopping, closed_on_round_2
from tests.orchestrator.watch_and_report.conftest import Watching

ENDINGS = ["closed", "cancelled"]
ENDED_AS = {"closed": CantRetry.CLOSED, "cancelled": CantRetry.CANCELLED}


def retry_of(stopping, name):
    flow = stopping.flow
    return Retried(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=stopping.place().round,
        by=WHO_CLOSED,
        at=flow.now,
        call_name=name,
    )


@pytest.mark.parametrize("how", ENDINGS)
def test_the_retry_lifts_the_stop_and_watch_and_report_runs_again(how):
    stopping = Stopping(how)
    stopping.stop()
    assert stopping.retry() == STORED
    [retried] = stopping.retries()
    assert (retried.stage, retried.round, retried.call_name, retried.by) == (
        Stage.WATCH_AND_REPORT,
        1,
        "",
        WHO_CLOSED,
    )
    assert stopping.place().stopped is None
    assert stopping.watching.run().kind is StepKind.FINISHED
    [line] = stopping.watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(stopping.flow))


def test_the_rerun_asks_again_only_the_delete_with_no_kept_reply():
    stopping = closed_on_round_2()
    stopping.stop()
    assert stopping.retry(round=2) == STORED
    assert stopping.watching.run().kind is StepKind.FINISHED
    first, second = (round_branch(stopping.flow.work_name(), round) for round in (1, 2))
    assert stopping.asked.count(first) == 1
    assert stopping.asked.count(second) == 2
    [line] = stopping.watching.lines()
    assert line.line == f"{deleted(stopping.flow, 1)}; {deleted(stopping.flow, 2)}"


def test_work_stopped_before_make_and_not_ended_is_still_refused_as_not_built_yet():
    watching = Watching()
    flow = watching.flow
    watching.run_to(Stage.MAKE)
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.MAKE,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="a stop",
        )
    )
    answer = Stopping(watching=watching).retry()
    assert answer == refused(Refusal.CANT_RETRY, CantRetry.STOPPED.value)
    assert flow.of(Retried) == []


def test_work_stopped_at_watch_and_report_and_not_ended_is_still_refused_as_not_built_yet():
    stopping = Stopping(watching=Watching())
    stopping.stop()
    answer = stopping.retry()
    assert answer == refused(Refusal.CANT_RETRY, CantRetry.STOPPED.value)
    assert CantRetry.STOPPED.value == "retrying stopped work isn't built yet"
    assert stopping.retries() == []


@pytest.mark.parametrize("how", ENDINGS)
def test_ended_work_that_isnt_stopped_is_still_refused_as_ended(how):
    stopping = Stopping(how)
    stopping.watching.run_to(Stage.WATCH_AND_REPORT)
    answer = stopping.retry()
    assert answer == refused(Refusal.CANT_RETRY, ENDED_AS[how].value)
    assert stopping.retries() == []


@pytest.mark.parametrize("how", ENDINGS)
def test_a_stop_after_the_retry_is_the_next_at_its_place_and_its_own_retry_lifts_it(how):
    stopping = Stopping(how, refusals=2)
    stopping.stop()
    stopping.retry()
    step = stopping.watching.run()
    assert step.kind is StepKind.STOPPED
    assert step.alert
    assert [stop.name for stop in stopping.stops()] == ["", "2"]
    assert stopping.place().stopped == stopping.stops()[1]
    assert stopping.retry() == STORED
    assert [retried.call_name for retried in stopping.retries()] == ["", "2"]
    assert stopping.watching.run().kind is StepKind.FINISHED


def test_a_retry_naming_a_stop_on_work_that_hadnt_ended_has_no_effect():
    stopping = Stopping(watching=Watching())
    stopping.stop()
    stopping.flow.record.add(retry_of(stopping, ""))
    assert stopping.place().stopped == stopping.stops()[0]
    assert stopping.flow.step().kind is StepKind.STOPPED


@pytest.mark.parametrize("how", ENDINGS)
def test_a_retry_that_lost_the_race_to_the_same_retry_is_stored(how):
    stopping = Stopping(how)
    stopping.stop()
    same = retry_of(stopping, "")
    spy = Spy(stopping.flow.record, before_add=lambda: stopping.flow.record.add(same))
    assert stopping.retry(record=spy) == STORED
    assert stopping.retries() == [same]


@pytest.mark.parametrize("how", ENDINGS)
def test_a_retry_whose_stop_was_lifted_and_the_work_stopped_again_is_stored(how):
    """The read after the add finds the work stopped again: its stop is lifted, so it's done, and
    not couldn't check."""
    stopping = Stopping(how, refusals=2)
    stopping.stop()

    def the_same_retry_then_the_rerun():
        stopping.flow.record.add(retry_of(stopping, ""))
        assert stopping.watching.run().kind is StepKind.STOPPED

    spy = Spy(stopping.flow.record, before_add=the_same_retry_then_the_rerun)
    answer = stopping.retry(record=spy)
    assert answer.taken is Taken.STORED
    assert [stop.name for stop in stopping.stops()] == ["", "2"]
    assert len(stopping.retries()) == 1


def test_a_retry_of_a_stop_after_the_end_naming_another_round_is_refused_and_adds_nothing():
    stopping = Stopping()
    stopping.stop()
    kept = list(stopping.flow.record.kept)
    answer = stopping.retry(round=2)
    assert answer.refusal is Refusal.CANT_RETRY
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.ANOTHER_ROUND.value}"
    assert stopping.flow.record.kept == kept
