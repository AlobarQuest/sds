"""Rule 23, the "add an answer" path's part: no answer or log repeats the login token, the reason,
or the work's name as it arrived. Each secret's shape comes from `sds.record.secret_samples`,
joined from pieces when the tests run.
"""

import logging

import pytest

from sds.decide.add_an_answer import add_an_answer
from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.values import fingerprint_of
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.entries import Answer, Answered
from sds.record.secret_samples import SECRET_SAMPLES
from tests.decide.conftest import to_decide

SAMPLES = pytest.mark.parametrize(
    ("kind", "value"), SECRET_SAMPLES, ids=[kind for kind, _ in SECRET_SAMPLES]
)


@SAMPLES
def test_rule_23_a_reason_with_a_secrets_shape_is_refused_and_never_repeated(
    at_decide, answer, arrival, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    found = answer(arrival(reason=f"because {value}"))
    assert found.refusal is Refusal.A_SECRET
    assert kind in found.reason
    assert value not in repr(found)
    assert value not in caplog.text
    assert at_decide.of(Answered) == []


@SAMPLES
def test_rule_23_a_name_with_a_secrets_shape_is_refused_and_never_repeated(
    at_decide, answer, arrival, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    found = answer(arrival(work=f"work {value}"))
    assert found.refusal is Refusal.A_SECRET
    assert value not in repr(found)
    assert value not in caplog.text


@pytest.mark.parametrize("field", ["work", "reason"])
def test_rule_23_a_field_that_holds_the_token_is_refused_and_never_repeated(
    at_decide, answer, arrival, token, field
):
    found = answer(arrival(**{field: f"text {token.reveal()}"}))
    assert found.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(found)
    assert at_decide.of(Answered) == []


def test_rule_23_no_answer_repeats_the_works_name_or_the_reason(flow, answer, arrival):
    """Stored, each refusal, and couldn't check, for a name and a reason no answer has a reason to
    say."""
    flow.work = "a-name-no-answer-says"
    reason = "a-reason-no-answer-says"
    sent = arrival(work=flow.work, reason=reason)
    found = [answer(sent)]
    to_decide(flow)
    found += [
        answer(sent),
        answer(sent),
        answer(arrival(work=flow.work, reason=f"{reason}, again")),
        answer(arrival(work=flow.work, reason=reason, fingerprint=fingerprint_of("other"))),
        answer(arrival(work=flow.work, reason=reason, number=2)),
        answer(arrival(work=flow.work, reason=reason, answer=Answer.REFUSE)),
    ]
    assert [each.taken for each in found] == [Taken.REFUSED, Taken.STORED, Taken.STORED] + [
        Taken.REFUSED
    ] * 4
    assert all(flow.work not in repr(each) and reason not in repr(each) for each in found)


def test_rule_23_a_checker_that_raises_with_the_token_never_repeats_it(at_decide, arrival):
    arrived = arrival()

    class Raises:
        def check(self, token):
            raise ValueError(f"bad token {token.reveal()}")

    found = add_an_answer(at_decide.record, Raises(), arrived)
    assert found.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(found)


def test_rule_23_a_checkers_reason_that_holds_the_token_never_repeats_it(at_decide, arrival):
    arrived = arrival()

    class Says:
        def check(self, token):
            return TokenAnswer(Checked.COULDNT_CHECK, reason=f"keys gone for {token.reveal()}")

    found = add_an_answer(at_decide.record, Says(), arrived)
    assert found.taken is Taken.COULDNT_CHECK
    assert arrived.token.reveal() not in repr(found)


def test_rule_23_the_arrival_never_shows_its_token_or_its_reason(arrival):
    arrived = arrival(reason="a-reason-the-arrival-never-shows")
    assert arrived.token.reveal() not in repr(arrived)
    assert "a-reason-the-arrival-never-shows" not in repr(arrived)
