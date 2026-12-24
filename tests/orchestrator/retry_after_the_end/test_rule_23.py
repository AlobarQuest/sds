"""Rule 23 and D-153: a retry's work name with a secret's shape is refused and never repeated; the
stop's name the retry holds is read from the record, never from what arrived; and the record
refuses a numbered stop whose reason holds a secret's shape, naming only its kind. Each secret's
shape comes from `sds.record.secret_samples`, joined from pieces when the tests run."""

import pytest

from sds.intake.answers import Refusal
from sds.orchestrator.entries import Stopped
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.retry_after_the_end.conftest import Stopping

IDS = [kind for kind, _ in SECRET_SAMPLES]


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=IDS)
def test_rule_23_a_work_name_with_a_secrets_shape_is_refused_and_never_repeated(kind, value):
    stopping = Stopping()
    stopping.stop()
    flow = stopping.flow
    arrived = RetryArrival(work=f"{flow.work} {value}", token=stopping.token, at=flow.now, round=1)
    answer = retry_the_work(
        flow.record, stopping.checker, arrived, limits=flow.limits, draft_tries=flow.draft_tries
    )
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert stopping.retries() == []


def test_rule_23_the_retry_holds_only_the_stops_name_from_the_record():
    stopping = Stopping(refusals=2)
    stopping.stop()
    stopping.retry()
    stopping.watching.run()
    stopping.retry()
    assert [retried.call_name for retried in stopping.retries()] == ["", "2"]


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=IDS)
def test_rule_23_the_record_refuses_a_numbered_stop_that_holds_a_secrets_shape(kind, value):
    stopping = Stopping()
    stopping.stop()
    flow = stopping.flow
    stop = Stopped(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=flow.instance,
        at=flow.now,
        reason=f"a reason {value}",
        number=2,
    )
    with pytest.raises(SecretInEntryError) as refused:
        flow.record.add(stop)
    assert kind in refused.value.kinds
    assert value not in str(refused.value)
    assert len(stopping.stops()) == 1
