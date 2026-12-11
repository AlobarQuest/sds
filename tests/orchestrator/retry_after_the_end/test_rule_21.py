"""Rule 21 and D-153: the Warden's retry of a stop on ended work restarts Watch and report's time
limit (D-135, D-146), a second take of it does no harm, and a stop after it is a new entry that
raises its own alert."""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED, Refusal, refused
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.retry_after_the_end.conftest import Stopping

SECOND = timedelta(seconds=1)
ENDED_AS = {"closed": CantRetry.CLOSED, "cancelled": CantRetry.CANCELLED}


def past(stopping, now):
    return stopping.flow.orchestrator.past_limit(stopping.flow.work, now)


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_the_limit_counts_from_the_retry(how):
    stopping = Stopping(how)
    stopping.stop()
    arrived = stopping.watching.arrival()
    limit = stopping.flow.limits.of(Stage.WATCH_AND_REPORT)
    retried_at = arrived + limit + SECOND
    assert past(stopping, retried_at) is not None
    assert stopping.retry(at=retried_at) == STORED
    assert stopping.place().limit_counts_from == retried_at
    assert past(stopping, retried_at + limit) is None
    late = past(stopping, retried_at + limit + SECOND)
    assert late is not None
    assert (late.stage, late.since, late.limit) == (Stage.WATCH_AND_REPORT, retried_at, limit)


def test_rule_21_a_retry_that_lifts_no_stop_restarts_nothing():
    stopping = Stopping(refusals=2)
    stopping.stop()
    arrived = stopping.watching.arrival()
    assert stopping.place().limit_counts_from == arrived


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_a_second_take_of_the_retry_does_no_harm(how):
    stopping = Stopping(how)
    stopping.stop()
    assert stopping.retry() == STORED
    kept = list(stopping.flow.record.kept)
    again = stopping.retry()
    assert again == refused(Refusal.CANT_RETRY, ENDED_AS[how].value)
    assert stopping.flow.record.kept == kept
    assert stopping.watching.run().kind is StepKind.FINISHED


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_a_stop_after_the_retry_is_a_new_entry_and_alerts(how):
    stopping = Stopping(how, refusals=2)
    stopping.stop()
    stopping.retry()
    step = stopping.watching.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    first, second = stopping.stops()
    assert (first.number, second.number) == (1, 2)
    assert first.key != second.key
    again = stopping.flow.step()
    assert (again.kind, again.reason, again.alert) == (StepKind.STOPPED, second.reason, True)
    assert len(stopping.stops()) == 2
