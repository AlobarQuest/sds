"""Rule 23, the Warden's close: no answer repeats the login token or the work's name as it arrived.
Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the tests run.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import Closed
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.close.conftest import Says, came_to_the_warden


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_name_with_a_secrets_shape_is_refused_and_never_repeated(
    flow, came, close, arrival, kind, value
):
    answer = close(arrival(work=f"work {value}"))
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert flow.of(Closed) == []


def test_rule_23_a_close_that_holds_its_own_token_is_refused_as_a_secret(
    flow, came, close, arrival, token
):
    answer = close(arrival(work=f"work {token.reveal()}"))
    assert answer.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(answer)
    assert flow.of(Closed) == []


def test_rule_23_no_answer_repeats_the_works_name(flow, close, arrival):
    """Refused, stored, and refused again, for a name that no answer has a reason to say."""
    flow.work = "a-name-no-answer-says"
    answers = [close(arrival(work=flow.work))]
    came_to_the_warden(flow)
    answers += [close(arrival(work=flow.work)) for _ in range(2)]
    assert [answer.taken for answer in answers] == [Taken.REFUSED, Taken.STORED, Taken.REFUSED]
    assert all(flow.work not in repr(answer) for answer in answers)


def test_rule_23_a_checker_that_raises_with_the_token_never_repeats_it(flow, came, close, arrival):
    arrived = arrival()

    class Raises:
        def check(self, token):
            raise ValueError(f"bad token {token.reveal()}")

    answer = close(arrived, by=Raises())
    assert answer.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(answer)


def test_rule_23_a_checkers_reason_that_holds_the_token_never_repeats_it(
    flow, came, close, arrival, token
):
    says = Says(TokenAnswer(Checked.COULDNT_CHECK, reason=f"keys gone for {token.reveal()}"))
    answer = close(arrival(), by=says)
    assert answer.taken is Taken.COULDNT_CHECK
    assert token.reveal() not in repr(answer)


def test_rule_23_the_arrival_never_shows_its_token(arrival):
    arrived = arrival()
    assert arrived.token.reveal() not in repr(arrived)
