"""SDS writes no retry at Propose yet: the Warden's act refuses a request whose drafts all failed,
in plain words, and adds nothing."""

from datetime import timedelta

from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import Retried
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.retrying import CantRetry
from sds.propose.draft_tries import MOST_TRIES
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.conftest import InMemoryRecord
from tests.propose.retried.test_rule_21 import failed_request
from tests.propose.station.conftest import WORDS, ScriptedModel, replied

__all__ = ["checker", "token"]


def test_a_retry_of_a_request_whose_drafts_failed_is_refused_in_plain_words(checker, token):
    record = InMemoryRecord()
    flow = failed_request(record, ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES))))
    before = list(record.kept)
    flow.now += timedelta(hours=2)
    arrived = RetryArrival(work=flow.work, token=token, at=flow.now, round=1)
    answer = retry_the_work(record, checker, arrived, limits=flow.limits)
    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert answer.reason.endswith(CantRetry.AT_PROPOSE.value)
    assert record.kept == before
    assert not flow.of(Retried)
