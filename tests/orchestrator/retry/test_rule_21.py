"""Rule 21, the Warden's retry: a retry sent again does no harm. It adds nothing more."""

from sds.intake.answers import STORED, Refusal
from tests.orchestrator.retry.conftest import retries_of


def test_rule_21_a_retry_sent_again_is_refused_and_adds_nothing(flow, stuck, retry):
    stuck()
    assert retry() == STORED
    kept = list(flow.record.kept)
    assert retry().refusal is Refusal.CANT_RETRY
    assert flow.record.kept == kept
    assert len(retries_of(flow)) == 1
