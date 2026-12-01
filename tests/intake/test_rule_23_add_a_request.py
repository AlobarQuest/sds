"""Rule 23 on the "add a request" path: the login token is kept nowhere and said nowhere, and a
request that holds a secret's shape is refused without being repeated.

Each value is built when the test runs.
"""

import logging

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.record.secret_samples import SECRET_SAMPLES


class Raises:
    """A checker whose error repeats the token it was given."""

    def check(self, token):
        raise RuntimeError(f"couldn't read {token.reveal()}")


class SaysCouldntCheck:
    """A checker whose reason repeats the token it was given."""

    def check(self, token):
        return TokenAnswer(Checked.COULDNT_CHECK, reason=f"no keys for {token.reveal()}")


def _all_kept(record, request):
    return repr(record.entries(request.name)) + repr([vars(e) for e in record.entries(request.name)])


def test_rule_23_the_token_is_never_kept_in_the_entry_or_said_in_the_answer(
    work_record, checker, asked, caplog
):
    caplog.set_level(logging.DEBUG)
    request = asked()
    answer = add_a_request(work_record, checker, request)
    assert answer.taken is Taken.STORED
    secret = request.token.reveal()
    assert secret not in _all_kept(work_record, request)
    assert secret not in repr(answer)
    assert secret not in repr(request)
    assert secret not in caplog.text


def test_rule_23_the_token_is_kept_nowhere_in_the_database(postgres_work_record, database, checker, asked):
    request = asked()
    assert add_a_request(postgres_work_record, checker, request).taken is Taken.STORED
    rows = database.rows(request.name)
    assert len(rows) == 1
    assert request.token.reveal() not in repr(rows)


@pytest.mark.parametrize("checker", [Raises(), SaysCouldntCheck()], ids=["raises", "says"])
def test_rule_23_a_checkers_words_never_repeat_the_token(work_record, asked, checker, caplog):
    caplog.set_level(logging.DEBUG)
    request = asked()
    answer = add_a_request(work_record, checker, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert request.token.reveal() not in repr(answer)
    assert request.token.reveal() not in caplog.text
    assert work_record.entries(request.name) == ()


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_secrets_shape_in_the_text_or_the_name_is_refused_and_never_repeated(
    work_spy, checker, asked, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    for request in (asked(text=f"Use {value} to log in."), asked(name=f"request {value}")):
        answer = add_a_request(work_spy, checker, request)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.A_SECRET
        assert kind in answer.reason
        assert value not in repr(answer)
    assert value not in caplog.text
    assert work_spy.calls == []


def test_rule_23_a_request_that_holds_its_own_login_token_is_refused_and_never_repeated(
    work_spy, checker, asked
):
    request = asked()
    secret = request.token.reveal()
    for holding in (asked(text=f"My token is {secret}"), asked(name=f"request {secret}")):
        answer = add_a_request(work_spy, checker, holding)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.A_SECRET
        assert secret not in repr(answer)
    assert work_spy.calls == []
