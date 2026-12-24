"""A retry of waiting work, on Release's own stage: the work waits after the write's tries were
used, the Warden's retry names the last try's reply, and Release's next step asks the write again
under the retry's name, so it has fresh tries."""

import secrets

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import PUT
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.waiting.conftest import past_the_limit
from tests.release.conftest import ANSWERS, Releasing, reading_flow
from tests.release.retried.conftest import after_retry


def retry(flow):
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrival = RetryArrival(work=flow.work, token=token, at=flow.now, round=1)
    return retry_the_work(
        flow.record,
        KnowsOneToken(token, who=flow.warden),
        arrival,
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


def test_a_retry_after_the_tries_were_used_gives_release_fresh_tries():
    releasing = Releasing(reading_flow())
    releasing.answer = ANSWERS["couldn't check"]
    flow = releasing.to_the_reply()
    releasing.through_the_tries()
    assert [reply.name for reply in releasing.replies()] == [
        try_name(PUT, number) for number in range(1, TRIES + 1)
    ]
    flow.now = past_the_limit(flow)
    assert retry(flow) == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.RELEASE, try_name(PUT, TRIES))
    kept = list(flow.record.kept)
    answer = retry(flow)
    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {CantRetry.NOT_STUCK_OR_WAITING.value}"
    assert flow.record.kept == kept
    assert len(flow.of(Retried)) == 1
    assert flow.step().kind is StepKind.RAN
    assert releasing.calls()[-1].name == after_retry(1)
