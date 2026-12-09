"""Where Release's time limit counts from once the Warden retries stuck work (HQ decision D-135).

It counts from the later of the work's arrival at Release and the Warden's last retry that counts
there. A retry counts when it answers a stuck entry before it, and comes before any stop and before
a close that counts. SDS's own tries restart nothing; `tests/orchestrator/test_rule_21.py` holds
that.
"""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Stopped
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import closed
from tests.orchestrator.retry.conftest import place_of
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry, stuck_entry

SECOND = timedelta(seconds=1)
SECOND_CALL = "merge-again"


def arrived_and_limit(flow):
    return flow.of(Moved)[-1].at, flow.limits.of(Stage.RELEASE)


def past(flow, now):
    return flow.orchestrator.past_limit(flow.work, now)


def stop(flow):
    return Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )


def stuck_again(flow, call_name=SECOND_CALL):
    add_refusal(flow, call_name)
    flow.record.add(stuck_entry(flow, call_name))


def test_a_retry_restarts_the_limit(flow, stuck, retry, arrival):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    retried_at = arrived + limit + SECOND
    assert retry(arrival(at=retried_at)) == STORED
    assert past(flow, retried_at + limit) is None
    late = past(flow, retried_at + limit + SECOND)
    assert late is not None
    assert (late.stage, late.since, late.limit) == (Stage.RELEASE, retried_at, limit)


def test_a_time_between_the_arrival_and_a_later_retry_is_within_the_limit(
    flow, stuck, retry, arrival
):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    assert retry(arrival(at=arrived + 3 * limit)) == STORED
    assert past(flow, arrived + 2 * limit) is None


def test_the_last_of_two_counting_retries_is_where_the_limit_counts_from(
    flow, stuck, retry, arrival
):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    first, last = arrived + limit, arrived + 3 * limit
    assert retry(arrival(at=first)) == STORED
    stuck_again(flow)
    assert retry(arrival(at=last)) == STORED
    assert place_of(flow).limit_counts_from == last
    late = past(flow, last + limit + SECOND)
    assert late is not None
    assert late.since == last


def test_a_retry_after_a_stop_restarts_nothing(flow, stuck):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    flow.record.add(stop(flow))
    flow.record.add(retried_entry(flow, at=arrived + limit))
    assert place_of(flow).limit_counts_from == arrived
    late = past(flow, arrived + limit + SECOND)
    assert late is not None
    assert late.since == arrived


def test_a_retry_after_a_close_that_counts_restarts_nothing(flow, stuck):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    flow.record.add(closed(flow, stage=Stage.RELEASE))
    flow.record.add(retried_entry(flow, at=arrived + limit))
    place = place_of(flow)
    assert place.closed is not None
    assert place.limit_counts_from == arrived


def test_a_retry_naming_no_stuck_entry_before_it_restarts_nothing(flow, stuck):
    """The record refuses such a retry, so `where_it_stands` is given the entries directly."""
    stuck()
    arrived, limit = arrived_and_limit(flow)
    retried = retried_entry(flow, SECOND_CALL, at=arrived + limit)
    entries = (*flow.record.entries(flow.work), retried, stuck_entry(flow, SECOND_CALL))
    place = where_it_stands(flow.work, entries)
    assert place is not None
    assert place.limit_counts_from == arrived
    late = flow.limits.past(place, arrived + limit + SECOND)
    assert late is not None
    assert late.since == arrived


def test_a_new_stuck_entry_after_the_retry_is_an_alert_at_once(flow, stuck, retry, arrival):
    stuck()
    arrived, limit = arrived_and_limit(flow)
    retried_at = arrived + limit + SECOND
    assert retry(arrival(at=retried_at)) == STORED
    stuck_again(flow)
    flow.now = retried_at + SECOND
    assert past(flow, flow.now) is None
    step = flow.step()
    assert step.kind is StepKind.STUCK
    assert step.alert


def test_a_place_that_doesnt_say_when_its_limit_counts_from_raises(flow):
    place = Place(work=flow.work, stage=Stage.RELEASE, round=1, arrived_at=flow.start)
    with pytest.raises(ValueError, match="when its limit counts from"):
        flow.limits.past(place, flow.start + flow.limits.of(Stage.RELEASE))
