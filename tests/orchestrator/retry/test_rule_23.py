"""Rule 23, the Warden's retry: no answer repeats the login token or the work's name as it arrived.
Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the tests run.
"""

import pytest

from sds.intake.answers import Refusal, Taken
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.retry.conftest import retries_of


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_name_with_a_secrets_shape_is_refused_and_never_repeated(
    flow, stuck, retry, arrival, kind, value
):
    stuck()
    answer = retry(arrival(work=f"work {value}"))
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert retries_of(flow) == []


def test_rule_23_a_retry_that_holds_its_own_token_is_refused_as_a_secret(
    flow, stuck, retry, arrival, token
):
    stuck()
    answer = retry(arrival(work=f"work {token.reveal()}"))
    assert answer.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(answer)
    assert retries_of(flow) == []


def test_rule_23_no_answer_repeats_the_works_name(flow, stuck, retry, arrival):
    """Refused, stored, and refused again, for a name that no answer has a reason to say."""
    flow.work = "a-name-no-answer-says"
    answers = [retry(arrival(work=flow.work))]
    stuck()
    answers += [retry(arrival(work=flow.work)) for _ in range(2)]
    assert [answer.taken for answer in answers] == [Taken.REFUSED, Taken.STORED, Taken.REFUSED]
    assert all(flow.work not in repr(answer) for answer in answers)


def test_rule_23_a_checker_that_raises_with_the_token_never_repeats_it(flow, stuck, retry, arrival):
    stuck()
    arrived = arrival()

    class Raises:
        def check(self, token):
            raise ValueError(f"bad token {token.reveal()}")

    answer = retry(arrived, by=Raises())
    assert answer.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(answer)


def test_rule_23_the_arrival_never_shows_its_token(arrival):
    arrived = arrival()
    assert arrived.token.reveal() not in repr(arrived)
