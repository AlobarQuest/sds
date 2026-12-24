"""Release after a retry the Warden made through `retry_the_work`, not added to the record by hand:
the write is asked again under the retry's name, in the same round."""

import secrets

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.release.stage import PUT
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.release.retried.conftest import after_retry


def test_release_asks_again_under_the_retrys_name_after_the_wardens_act(retrying):
    flow = retrying.flow
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrival = RetryArrival(work=flow.work, token=token, at=flow.now, round=1)
    checker = KnowsOneToken(token, who=flow.warden)
    assert (
        retry_the_work(
            flow.record, checker, arrival, limits=flow.limits, draft_tries=flow.draft_tries
        )
        == STORED
    )
    assert flow.step().kind is StepKind.RAN
    assert [call.name for call in retrying.calls()] == [PUT, after_retry(1)]
    assert {call.round for call in retrying.calls()} == {1}
