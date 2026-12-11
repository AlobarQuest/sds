"""Rule 21 and D-153: once the Warden closes stopped work a second time, no stop alert and no
past-limit alert stays raised; a retry and a third close are refused as closed; a retry kept after
it, in a race, has no effect and restarts nothing; and a second take of the close does no harm."""

import pytest

from sds.intake.answers import STORED, Refusal, refused
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED, Spy
from tests.orchestrator.second_close.conftest import ENDINGS, SECOND, Ending, far_past_the_limit

CLOSED = refused(Refusal.CANT_CLOSE, CantClose.CLOSED.value)


def past(ending, now):
    return ending.flow.orchestrator.past_limit(ending.flow.work, now)


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_no_stop_or_past_limit_alert_stays_raised(how):
    ending = Ending(how)
    step = ending.stop()
    assert step.alert
    assert past(ending, far_past_the_limit(ending)) is not None
    ending.close()
    step = ending.flow.step()
    assert (step.kind, step.alert) == (StepKind.CLOSED, False)
    assert past(ending, far_past_the_limit(ending)) is None


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_retry_and_a_third_close_after_it_are_refused_as_closed(how):
    ending = Ending(how)
    ending.stop()
    ending.close()
    kept = list(ending.flow.record.kept)
    assert ending.retry() == refused(Refusal.CANT_RETRY, CantRetry.CLOSED.value)
    assert ending.close() == CLOSED
    assert ending.flow.record.kept == kept


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_second_take_of_the_close_does_no_harm(how):
    ending = Ending(how)
    ending.stop()
    assert ending.close() == STORED
    kept = list(ending.flow.record.kept)
    assert ending.close() == CLOSED
    assert ending.flow.record.kept == kept
    assert ending.flow.step().kind is StepKind.CLOSED


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_close_that_lost_the_race_to_the_same_close_is_stored_as_already_done(how):
    ending = Ending(how)
    ending.stop()
    sent = []

    def the_same_close_first():
        sent.append(ending.close())

    spy = Spy(ending.flow.record, before_add=the_same_close_first)
    assert ending.close(record=spy) == STORED
    assert sent == [STORED]
    assert len([close for close in ending.closes() if close.second]) == 1


def retry_of_the_stop(ending, at):
    flow = ending.flow
    return Retried(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=ending.place().round,
        by=WHO_CLOSED,
        at=at,
        call_name="",
    )


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_retry_kept_after_the_second_close_has_no_effect(how):
    ending = Ending(how)
    ending.stop()
    ending.close()
    late = far_past_the_limit(ending)
    ending.flow.record.add(retry_of_the_stop(ending, late))
    place = ending.place()
    assert place.limit_counts_from == ending.watching.arrival()
    assert place.stopped is None
    assert place.closed_again == ending.second()
    assert ending.flow.step().kind is StepKind.CLOSED
    assert past(ending, late + SECOND) is None


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_retry_that_lost_the_race_to_the_second_close_isnt_stored(how):
    ending = Ending(how)
    ending.stop()
    spy = Spy(ending.flow.record, before_add=lambda: ending.close())
    answer = ending.retry(record=spy)
    assert answer == refused(Refusal.CANT_RETRY, CantRetry.CLOSED.value)
    assert len(ending.retries()) == 1
    assert ending.place().closed_again == ending.second()
    assert ending.place().limit_counts_from == ending.watching.arrival()


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_only_a_retry_before_the_second_close_lifts_a_stop(how):
    ending = Ending(how, refusals=2)
    ending.stop()
    assert ending.retry() == STORED
    assert ending.watching.run().kind is StepKind.STOPPED
    assert ending.close() == STORED
    place = ending.place()
    assert place.stopped is None
    assert place.closed_again == ending.second()
    [lifting] = ending.retries()
    assert place.limit_counts_from == lifting.at


ENDED_AS = {"closed": CantClose.CLOSED, "cancelled": CantClose.CANCELLED}


@pytest.mark.parametrize("how", ENDINGS)
def test_rule_21_a_second_close_that_lost_the_race_to_a_retry_doesnt_block_the_next(how):
    """The retry lifts stop 1 first, so the second close of stop 1 is kept with no effect. The
    rerun stops again, and the second close of stop 2 counts and ends the work."""
    ending = Ending(how, refusals=2)
    ending.stop()
    spy = Spy(ending.flow.record, before_add=lambda: ending.retry())
    assert ending.close(record=spy) == refused(Refusal.CANT_CLOSE, ENDED_AS[how].value)
    [lost] = [close for close in ending.closes() if close.second]
    assert (lost.ends_stop, ending.place().closed_again) == (1, None)
    assert ending.watching.run().kind is StepKind.STOPPED
    assert ending.close() == STORED
    later = ending.place().closed_again
    assert later is not None
    assert (later.ends_stop, later.name) == (2, "second 2")
    assert ending.place().stopped is None
    step = ending.flow.step()
    assert (step.kind, step.alert) == (StepKind.CLOSED, False)
    assert past(ending, far_past_the_limit(ending)) is None
