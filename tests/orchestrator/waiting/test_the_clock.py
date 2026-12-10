"""Where Release's time limit counts from after the Warden retries waiting work (D-146 A).

A retry of work waiting at Release restarts the limit, as a retry of stuck work does (D-135): the
limit counts from the later of the work's arrival at Release and the Warden's last retry there that
counts. A retry counts when a `Replied` at Release of its call name comes before it in the record,
and it comes before any stop and before a close. The work stays at Release.
"""

from datetime import timedelta

from sds.intake.answers import STORED
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Replied, Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import closed
from tests.orchestrator.retry.conftest import place_of
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry
from tests.orchestrator.waiting.conftest import REPLIED, arrived_at_release

SECOND = timedelta(seconds=1)
LATER = "write-the-candidate-again"


def limit(flow):
    return flow.limits.of(Stage.RELEASE)


def past(flow, now):
    return flow.orchestrator.past_limit(flow.work, now)


def reply(flow, call_name, stage=Stage.RELEASE):
    return Replied(
        work=flow.work,
        stage=stage,
        round=1,
        at=flow.now,
        by=flow.module_actor,
        call_name=call_name,
        reply=Reply(flow.module_actor, "an answer"),
    )


def place_given(flow, *entries):
    """Where the work stands with these entries after the record's own, given directly, since
    the record refuses some of them."""
    place = where_it_stands(flow.work, (*flow.record.entries(flow.work), *entries))
    assert place is not None
    return place


def test_a_retry_of_waiting_work_restarts_the_limit(flow, waiting, retry):
    waiting()
    retried_at = flow.now
    assert retry() == STORED
    assert len(flow.of(Retried)) == 1
    assert place_of(flow).limit_counts_from == retried_at
    assert past(flow, retried_at) is None
    assert past(flow, retried_at + limit(flow)) is None
    late = past(flow, retried_at + limit(flow) + SECOND)
    assert late is not None
    assert (late.stage, late.since) == (Stage.RELEASE, retried_at)
    assert place_of(flow).stage is Stage.RELEASE


def test_the_last_of_two_counting_retries_of_waiting_work_is_where_the_limit_counts_from(
    flow, waiting, retry
):
    waiting()
    first = flow.now
    assert retry() == STORED
    add_refusal(flow, LATER)
    last = first + limit(flow) + SECOND
    assert retry(last) == STORED
    assert [entry.call_name for entry in flow.of(Retried)] == [REPLIED, LATER]
    assert place_of(flow).limit_counts_from == last
    late = past(flow, last + limit(flow) + SECOND)
    assert late is not None
    assert late.since == last


def test_a_retry_of_waiting_work_after_a_stop_restarts_nothing(flow, waiting):
    waiting()
    stop = Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )
    flow.record.add(stop)
    flow.record.add(retried_entry(flow, REPLIED))
    assert place_of(flow).limit_counts_from == arrived_at_release(flow)


def test_a_retry_of_waiting_work_after_a_close_restarts_nothing(flow, waiting):
    waiting()
    flow.record.add(closed(flow, stage=Stage.RELEASE))
    flow.record.add(retried_entry(flow, REPLIED))
    place = place_of(flow)
    assert place.closed is not None
    assert place.limit_counts_from == arrived_at_release(flow)


def test_a_retry_naming_a_reply_at_another_stage_restarts_nothing(flow, waiting):
    waiting()
    place = place_given(flow, reply(flow, LATER, Stage.VERIFY), retried_entry(flow, LATER))
    assert place.limit_counts_from == arrived_at_release(flow)


def test_a_reply_that_comes_after_the_retry_doesnt_make_it_count(flow, waiting):
    waiting()
    place = place_given(flow, retried_entry(flow, LATER), reply(flow, LATER))
    assert place.limit_counts_from == arrived_at_release(flow)
