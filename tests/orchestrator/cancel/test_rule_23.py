"""Rule 23, the "cancel my work" path's part: no answer or log repeats the login token or the work's
name as it arrived. Each secret's shape comes from `sds.record.secret_samples`, joined from pieces
when the tests run.
"""

import logging

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.cancel_my_work import cancel_my_work
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_name_with_a_secrets_shape_is_refused_and_never_repeated(
    flow, cancel, arrival, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    flow.run_to(Stage.MAKE)
    answer = cancel(arrival(work=f"work {value}"))
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert value not in caplog.text
    assert flow.of(Cancelled) == []


def test_rule_23_a_name_that_holds_the_token_is_refused_and_never_repeated(
    flow, cancel, arrival, token
):
    answer = cancel(arrival(work=f"work {token.reveal()}", token=token))
    assert answer.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(answer)


def test_rule_23_no_answer_repeats_the_works_name(flow, cancel, arrival):
    """Stored, each refusal, and couldn't check, for a name that no answer has a reason to say."""
    flow.work = "a-name-no-answer-says"
    answers = [cancel(arrival(work=flow.work))]
    flow.run_to(Stage.MAKE)
    answers += [cancel(arrival(work=flow.work)) for _ in range(2)]
    assert [answer.taken for answer in answers] == [Taken.REFUSED, Taken.STORED, Taken.REFUSED]
    assert all(flow.work not in repr(answer) for answer in answers)


def test_rule_23_a_checker_that_raises_with_the_token_never_repeats_it(flow, arrival):
    flow.run_to(Stage.MAKE)
    arrived = arrival()

    class Raises:
        def check(self, token):
            raise ValueError(f"bad token {token.reveal()}")

    answer = cancel_my_work(flow.record, Raises(), arrived)
    assert answer.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(answer)


def test_rule_23_a_checkers_reason_that_holds_the_token_never_repeats_it(flow, arrival):
    flow.run_to(Stage.MAKE)
    arrived = arrival()

    class Says:
        def check(self, token):
            return TokenAnswer(Checked.COULDNT_CHECK, reason=f"keys gone for {token.reveal()}")

    answer = cancel_my_work(flow.record, Says(), arrived)
    assert answer.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(answer)


def test_rule_23_the_arrival_never_shows_its_token(arrival):
    arrived = arrival()
    assert arrived.token.reveal() not in repr(arrived)
