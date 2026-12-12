"""Rule 21, for work stuck at Watch and report: the Warden's retry that names the stuck entry
restarts the time limit from the retry's time (D-135, D-146), and a retry with no effect, after a
stop or after the Warden's close, restarts nothing. A retry that lifts a stop still counts (D-153),
and the last retry of either kind is the one the limit counts from."""

from dataclasses import replace
from datetime import timedelta

from sds.orchestrator.entries import Closed, Moved
from sds.orchestrator.place import where_it_stands
from tests.orchestrator.stuck_at_watch.conftest import at_watch, retried_entry, stopped


def limit_counts_from(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place.limit_counts_from


def arrived(flow):
    return flow.of(Moved)[-1].at


def later_retry(flow, hours=2, **changes):
    flow.now += timedelta(hours=hours)
    entry = retried_entry(flow, **changes)
    flow.record.add(entry)
    return entry


def close(flow):
    flow.record.add(Closed(**at_watch(flow), by=flow.warden, account="the revert was refused"))


def test_rule_21_the_stuck_work_counts_from_its_arrival(flow, stuck):
    stuck()
    assert limit_counts_from(flow) == arrived(flow)


def test_rule_21_the_wardens_retry_restarts_the_limit_from_its_time(flow, stuck):
    stuck()
    retry = later_retry(flow)
    assert retry.at > arrived(flow)
    assert limit_counts_from(flow) == retry.at


def test_rule_21_a_retry_after_a_stop_restarts_nothing(flow, stuck):
    stuck()
    flow.record.add(stopped(flow))
    later_retry(flow)
    assert limit_counts_from(flow) == arrived(flow)


def test_rule_21_a_retry_after_the_wardens_close_restarts_nothing(flow, stuck):
    stuck()
    close(flow)
    later_retry(flow)
    assert limit_counts_from(flow) == arrived(flow)


def test_rule_21_the_last_retry_counts_when_a_lift_follows_a_retry_of_stuck_work(flow, stuck):
    stuck()
    answered = later_retry(flow)
    close(flow)
    flow.record.add(replace(stopped(flow), at=flow.now))
    lift = later_retry(flow, call_name="")
    assert lift.names_a_stop
    assert lift.at > answered.at
    assert limit_counts_from(flow) == lift.at
