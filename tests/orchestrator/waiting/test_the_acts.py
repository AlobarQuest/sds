"""The Warden's retry and close of work waiting at Release, through the test record (HQ decisions
D-144 and D-145)."""

from datetime import timedelta

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Closed, Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.stuck.conftest import add_refusal
from tests.orchestrator.waiting.conftest import REPLIED, arrived_at_release

LATER = "write-the-candidate-again"


def cant_retry(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_RETRY
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {why.value}"


def test_waiting_work_gets_one_retry_naming_the_latest_reply_at_release(flow, waiting, retry):
    waiting()
    add_refusal(flow, LATER, flow.visits()[-1][1])
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, 1, WHO_CLOSED)
    assert entry.call_name == LATER


def test_a_retry_sent_again_within_the_restarted_limit_is_refused_and_adds_nothing(
    flow, waiting, retry
):
    waiting()
    assert retry() == STORED
    kept = list(flow.record.kept)
    cant_retry(retry(flow.now + timedelta(minutes=1)), CantRetry.NOT_STUCK_OR_WAITING)
    assert flow.record.kept == kept
    assert [entry.call_name for entry in flow.of(Retried)] == [REPLIED]


def test_work_at_release_within_its_limit_isnt_retried(flow, waiting, retry):
    waiting(late=False)
    cant_retry(retry(), CantRetry.NOT_STUCK_OR_WAITING)
    assert flow.of(Retried) == []


def test_a_time_before_the_arrival_is_read_as_not_past_and_refused(flow, waiting, retry, close):
    """`TimeLimits.past` raises for such a time; the acts read it as not waiting, and raise
    nothing."""
    waiting()
    before = arrived_at_release(flow) - timedelta(seconds=1)
    cant_retry(retry(before), CantRetry.NOT_STUCK_OR_WAITING)
    assert close(before).refusal is Refusal.CANT_CLOSE
    assert flow.of(Retried) == []
    assert flow.of(Closed) == []


def test_a_call_that_is_out_refuses_the_retry(flow, waiting, retry):
    waiting()
    call = ModuleCall(name=LATER, ask="made-up", module="module-1")
    flow.record.add(
        Called(
            work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, call=call
        )
    )
    cant_retry(retry(), CantRetry.A_CALL_IS_OUT)
    assert flow.of(Retried) == []


def test_waiting_work_with_nothing_replied_isnt_retried(flow, retry):
    flow.run_to(Stage.RELEASE)
    flow.now = arrived_at_release(flow) + flow.limits.of(Stage.RELEASE) + timedelta(seconds=1)
    cant_retry(retry(), CantRetry.NOTHING_REPLIED)
    assert flow.of(Retried) == []


def test_waiting_work_gets_one_close(flow, waiting, close):
    waiting()
    assert close() == STORED
    [entry] = flow.of(Closed)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, 1, WHO_CLOSED)


def test_work_at_release_within_its_limit_isnt_closed(flow, waiting, close):
    waiting(late=False)
    assert close().refusal is Refusal.CANT_CLOSE
    assert flow.of(Closed) == []


def test_a_retry_of_waiting_work_naming_another_round_is_refused_and_adds_nothing(
    flow, waiting, retry
):
    waiting()
    kept = list(flow.record.kept)
    cant_retry(retry(round=2), CantRetry.ANOTHER_ROUND)
    assert flow.record.kept == kept
