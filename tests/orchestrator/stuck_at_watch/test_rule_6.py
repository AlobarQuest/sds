"""Rule 6, for work stuck at Watch and report (D-154 addition 2, D-158): the record says the work is
stuck there, and the Warden's retry that names the stuck entry answers it."""

from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck_at_watch.conftest import (
    add_refusal,
    retried_entry,
    stopped,
    stuck_entry,
)


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def test_rule_6_a_stuck_entry_at_watch_and_report_is_where_the_work_stands(flow, stuck):
    entry = stuck()
    place = place_of(flow)
    assert (place.stage, place.stuck) == (Stage.WATCH_AND_REPORT, entry)


def test_rule_6_the_wardens_retry_naming_it_answers_it(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck is None


def test_rule_6_a_retry_answers_only_the_stuck_entry_it_names(flow, stuck):
    first = stuck()
    add_refusal(flow, "revert again")
    later = stuck_entry(flow, "revert again")
    flow.record.add(later)
    flow.record.add(retried_entry(flow, first.call_name))
    assert place_of(flow).stuck == later


def test_rule_6_a_retry_after_a_stop_leaves_the_work_stuck(flow, stuck):
    raised = stuck()
    flow.record.add(stopped(flow))
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck == raised
