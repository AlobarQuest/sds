"""D-153: work closed or cancelled, and stopped at Watch and report, may be closed a second time.
The second close ends the work where it stands: the stage doesn't run again, and no call is placed.
Every other close of closed or cancelled work is refused as before, and a first close of stopped
work that hadn't ended keeps D-150's behavior."""

import pytest

from sds.intake.answers import STORED, Refusal, refused
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Stopped
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.second_close.conftest import ENDINGS, Ending, closed_at_watch_and_report
from tests.orchestrator.watch_and_report.conftest import Watching

ENDED_AS = {"closed": CantClose.CLOSED, "cancelled": CantClose.CANCELLED}


def assert_ended_where_it_stands(ending):
    """The step ends the work as closed, and runs nothing: no line, no call, no module asked."""
    flow = ending.flow
    kept = list(flow.record.kept)
    asked = len(ending.asked)
    for _ in range(2):
        step = flow.step()
        assert (step.kind, step.alert) == (StepKind.CLOSED, False)
    assert flow.record.kept == kept
    assert len(ending.asked) == asked
    assert ending.watching.lines() == []


@pytest.mark.parametrize("how", ENDINGS)
def test_ended_and_stopped_work_closed_again_is_stored_and_ends_where_it_stands(how):
    ending = Ending(how)
    ending.stop()
    calls = len(ending.flow.of(Called))
    assert ending.close() == STORED
    second = ending.second()
    assert (second.stage, second.round, second.by, second.name) == (
        Stage.WATCH_AND_REPORT,
        1,
        WHO_CLOSED,
        "second",
    )
    place = ending.place()
    assert place.closed_again == second
    assert place.stopped is None
    assert place.ends_at_once
    assert_ended_where_it_stands(ending)
    assert len(ending.flow.of(Called)) == calls


def test_the_first_close_stays_the_close_its_readers_read():
    ending = Ending("closed")
    ending.stop()
    [first] = ending.closes()
    ending.close()
    place = ending.place()
    assert place.closed == first
    assert not first.second
    assert place.cancelled is None


def test_cancelled_work_closed_again_keeps_its_cancel_and_is_read_as_closed():
    ending = Ending("cancelled")
    ending.stop()
    ending.close()
    place = ending.place()
    assert place.cancelled is not None
    assert place.closed is None
    assert place.closed_again == ending.second()
    assert ending.flow.step().kind is StepKind.CLOSED


def test_work_first_closed_at_watch_and_report_is_closed_again_at_the_same_place():
    ending = closed_at_watch_and_report()
    ending.stop()
    assert ending.close() == STORED
    first, second = ending.closes()
    assert (first.stage, first.round) == (second.stage, second.round)
    assert first.key != second.key
    assert ending.place().closed == first
    assert ending.place().closed_again == second
    assert_ended_where_it_stands(ending)


@pytest.mark.parametrize("how", ENDINGS)
def test_a_close_after_a_retry_lifted_the_stop_is_refused_as_ended(how):
    ending = Ending(how)
    ending.stop()
    assert ending.retry() == STORED
    assert ending.close() == refused(Refusal.CANT_CLOSE, ENDED_AS[how].value)
    assert [close.second for close in ending.closes()] in ([], [False])


@pytest.mark.parametrize("how", ENDINGS)
def test_ended_work_with_no_stop_is_refused_as_ended(how):
    ending = Ending(how)
    ending.watching.run_to(Stage.WATCH_AND_REPORT)
    assert ending.close() == refused(Refusal.CANT_CLOSE, ENDED_AS[how].value)


@pytest.mark.parametrize("how", ENDINGS)
def test_ended_work_stopped_at_another_stage_is_refused_as_ended(how):
    """The stop names Make, and the work stands at Verify."""
    ending = Ending(how)
    flow = ending.flow
    place = ending.place()
    assert place.stage is Stage.VERIFY
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.MAKE,
            round=place.round,
            by=flow.instance,
            at=flow.now,
            reason="a stop the test adds",
        )
    )
    assert ending.place().stopped is not None
    assert ending.close() == refused(Refusal.CANT_CLOSE, ENDED_AS[how].value)
    assert ending.place().closed_again is None


def test_a_first_close_of_stopped_work_that_hadnt_ended_keeps_its_behavior():
    """D-150: the close lifts the stop, and Watch and report runs its deletes."""
    ending = Ending(watching=Watching())
    ending.stop()
    assert ending.close() == STORED
    [first] = ending.closes()
    assert not first.second
    place = ending.place()
    assert (place.closed, place.closed_again, place.stopped) == (first, None, None)
    assert ending.watching.run().kind is StepKind.FINISHED
    assert len(ending.watching.lines()) == 1
