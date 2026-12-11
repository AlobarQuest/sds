"""Rule 23 and D-153: a close's work name with a secret's shape is refused and never repeated; the
second close's account holds only SDS's own round branch names; and the record refuses a second
close whose account holds a secret's shape, naming only its kind. Each secret's shape comes from
`sds.record.secret_samples`, joined from pieces when the tests run."""

import pytest

from sds.intake.answers import Refusal
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from sds.record.errors import SecretInEntryError
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.second_close.conftest import Ending, left

IDS = [kind for kind, _ in SECRET_SAMPLES]


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=IDS)
def test_rule_23_a_work_name_with_a_secrets_shape_is_refused_and_never_repeated(kind, value):
    ending = Ending()
    ending.stop()
    flow = ending.flow
    arrived = CloseArrival(work=f"{flow.work} {value}", token=ending.token, at=flow.now)
    answer = close_the_work(flow.record, ending.checker, arrived, limits=flow.limits)
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert len(ending.closes()) == 1


def test_rule_23_the_account_holds_only_the_round_branch_sds_named():
    ending = Ending()
    ending.stop()
    ending.close()
    assert ending.second().account == left(ending.flow, 1)


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=IDS)
def test_rule_23_the_record_refuses_a_second_close_whose_account_holds_a_secrets_shape(kind, value):
    ending = Ending()
    ending.stop()
    flow = ending.flow
    second = Closed(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=WHO_CLOSED,
        at=flow.now,
        account=f"an account {value}",
        second=True,
    )
    with pytest.raises(SecretInEntryError) as refused:
        flow.record.add(second)
    assert kind in refused.value.kinds
    assert value not in str(refused.value)
    assert len(ending.closes()) == 1
