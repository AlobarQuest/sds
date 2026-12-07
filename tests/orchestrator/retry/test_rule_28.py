"""Rule 28, the Warden's retry: a retry is only added, and nothing already in the record changes,
even when a close wins the race against it."""

from sds.intake.answers import Refusal
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import Spy, closed
from tests.orchestrator.retry.conftest import retries_of


def test_rule_28_the_retry_only_adds(flow, stuck, retry):
    stuck()
    before = list(flow.record.kept)
    retry()
    assert flow.record.kept[: len(before)] == before
    assert len(flow.record.kept) == len(before) + 1


def test_rule_28_a_retry_that_loses_to_a_close_edits_nothing(flow, stuck, retry):
    stuck()
    first = closed(flow, stage=Stage.RELEASE)
    before = list(flow.record.kept) + [first]
    answer = retry(record=Spy(flow.record, before_add=lambda: flow.record.add(first)))
    assert answer.refusal is Refusal.CANT_RETRY
    assert flow.record.kept[: len(before)] == before
    assert len(retries_of(flow)) == 1
