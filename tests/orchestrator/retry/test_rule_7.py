"""Rule 7, the Warden's retry: it adds a `Retried` and nothing else. No approval, no answer, no
directive, and nothing already in the record changes."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage


def test_rule_7_the_retry_adds_only_a_retried(flow, stuck, retry):
    stuck()
    before = list(flow.record.entries(flow.work))
    assert retry() == STORED
    after = list(flow.record.entries(flow.work))
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Retried


def test_rule_7_a_refused_retry_at_decide_adds_nothing(flow, retry):
    """Work waiting at Decide isn't stuck, so a retry can't stand in for the client's answer."""
    flow.run_to(Stage.DECIDE)
    before = list(flow.record.entries(flow.work))
    assert retry().refusal is Refusal.CANT_RETRY
    assert list(flow.record.entries(flow.work)) == before
