"""Rule 21, the Warden's retry: a retry sent again does no harm. It adds nothing more, even once
the work has gone round again and is stuck in a later round."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.entries import Moved
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.retry.conftest import retries_of
from tests.orchestrator.stuck.conftest import add_refusal, stuck_entry

THE_SECOND_ROUND = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)


def test_rule_21_a_retry_sent_again_is_refused_and_adds_nothing(flow, stuck, retry):
    stuck()
    assert retry() == STORED
    kept = list(flow.record.kept)
    assert retry().refusal is Refusal.CANT_RETRY
    assert flow.record.kept == kept
    assert len(retries_of(flow)) == 1


def test_rule_21_a_retry_sent_again_after_the_work_went_round_again_retries_nothing(
    flow, stuck, retry, arrival
):
    """The retry of round 1 lifts its stuck entry; the work goes round again and is stuck at
    Release in round 2. The first retry, sent again, names round 1, and the record adds nothing."""
    stuck()
    assert retry(arrival(round=1)) == STORED
    for stage in THE_SECOND_ROUND:
        flow.record.add(Moved(work=flow.work, stage=stage, round=2, by=flow.instance, at=flow.now))
    add_refusal(flow, round=2)
    flow.record.add(stuck_entry(flow, round=2))
    kept = list(flow.record.kept)
    again = retry(arrival(round=1))
    assert again.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.ANOTHER_ROUND.value}"
    assert flow.record.kept == kept
    assert retry(arrival(round=2)) == STORED
    assert [entry.round for entry in retries_of(flow)] == [1, 2]
