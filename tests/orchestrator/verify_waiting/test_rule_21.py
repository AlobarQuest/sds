"""Rule 21 at Verify, the Warden's retry: a retry of work waiting at Verify asks each read afresh,
so Verify's check runs again, and restarts Verify's time limit (D-135, read for Verify). A retry
sent again within the restarted limit, or after a close, adds nothing."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.verify.stage import FILES_READ, MEMBER_CHECKS
from tests.orchestrator.verify_waiting.conftest import SECOND

AFTER_THE_RETRY = ", after the Warden's retry 1"


def test_rule_21_the_retry_reruns_verifys_check_on_fresh_reads(waiting, retry):
    flow = waiting.flow
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.VERIFY, try_name(FILES_READ, TRIES))
    waiting.read = None
    for kind in (StepKind.RAN, StepKind.REPLIED, StepKind.RAN, StepKind.REPLIED):
        assert flow.step().kind is kind
    assert [reply.name for reply in waiting.replies()][-2:] == [
        FILES_READ + AFTER_THE_RETRY,
        MEMBER_CHECKS + AFTER_THE_RETRY,
    ]
    assert waiting.outcome() is Outcome.DONE


def test_rule_21_the_retry_restarts_verifys_time_limit(waiting, retry):
    flow = waiting.flow
    orchestrator = flow.orchestrator
    assert orchestrator.past_limit(flow.work, flow.now) is not None
    assert retry() == STORED
    limit = flow.limits.of(Stage.VERIFY)
    assert orchestrator.past_limit(flow.work, flow.now + limit) is None
    past = orchestrator.past_limit(flow.work, flow.now + limit + SECOND)
    assert past is not None
    assert (past.stage, past.since) == (Stage.VERIFY, flow.now)


def test_rule_21_a_retry_sent_again_within_the_restarted_limit_adds_nothing(waiting, retry):
    flow = waiting.flow
    assert retry() == STORED
    kept = list(flow.record.kept)
    again = retry()
    assert again.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.NOT_STUCK_OR_WAITING.value}"
    assert flow.record.kept == kept


def test_rule_21_a_retry_after_the_close_adds_nothing_and_asks_no_read(waiting, retry, close):
    flow = waiting.flow
    assert close() == STORED
    kept = list(flow.record.kept)
    after = retry()
    assert after.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.CLOSED.value}"
    assert flow.record.kept == kept
    files_calls = len(waiting.files_calls())
    flow.step()
    assert len(waiting.files_calls()) == files_calls
    assert flow.of(Retried) == []
