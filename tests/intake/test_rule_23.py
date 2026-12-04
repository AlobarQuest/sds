"""Rule 23 at Intake's two doors: what holds a secret's shape is refused.

Neither the answer nor a log repeats what it held. On the "add a request" path, the login token is
kept nowhere and said nowhere. Each value is built when the test runs.
"""

import logging
from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.record.secret_samples import SECRET_SAMPLES
from tests.intake.conftest import happened


def _in_each_field(reported, value):
    """The value in each of the fact's texts, and in its member's names and its actor's name."""
    fact = reported()
    return {
        "its name": reported(fact=f"backup {value}"),
        "what happened": reported(happened=f"a backup ran: {value}"),
        "its actor's name": reported(by=replace(fact.by, name=value)),
        "its client's name": reported(member=replace(fact.member, client=f"client {value}")),
        "its member's name": reported(member=replace(fact.member, name=value)),
    }


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_secrets_shape_in_any_field_is_refused_and_never_repeated(
    spy, portfolio, reported, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    for where, fact in _in_each_field(reported, value).items():
        answer = happened(spy, portfolio, fact)
        assert answer.taken is Taken.REFUSED, where
        assert answer.refusal is Refusal.A_SECRET, where
        assert kind in answer.reason, where
        assert value not in repr(answer), where
    assert value not in caplog.text
    assert spy.calls == []


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_secrets_shape_in_a_value_is_refused_and_never_repeated(
    spy, work_spy, portfolio, of_a_kind, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    answer = happened(spy, portfolio, of_a_kind(values=(("from", "1.9"), ("to", value))), work_spy)
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.A_SECRET
    assert kind in answer.reason
    assert value not in repr(answer)
    assert value not in caplog.text
    assert (spy.calls, work_spy.calls) == ([], [])


def test_rule_23_a_secret_is_refused_whatever_the_members_list_says(spy, reported):
    """A member the list doesn't hold, or a list that can't be read, never names the secret."""
    _, value = SECRET_SAMPLES[2]
    fact = reported(member=replace(reported().member, name=value))
    for members in (None, "a list"):
        answer = happened(spy, members, fact)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.A_SECRET
        assert value not in repr(answer)
    assert spy.calls == []


class _Unscreened:
    """A record that doesn't screen, and whose error repeats what it was given."""

    def entries(self, member):
        return ()

    def add(self, entry):
        raise RuntimeError(f"refused {entry!r}")


def test_rule_23_a_records_error_isnt_repeated_in_the_answer(portfolio, reported):
    answer = happened(_Unscreened(), portfolio, reported(happened="private words"))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "RuntimeError" in answer.reason
    assert "private words" not in repr(answer)


class Raises:
    """A checker whose error repeats the token it was given."""

    def check(self, token):
        raise RuntimeError(f"couldn't read {token.reveal()}")


class SaysCouldntCheck:
    """A checker whose reason repeats the token it was given."""

    def check(self, token):
        return TokenAnswer(Checked.COULDNT_CHECK, reason=f"no keys for {token.reveal()}")


def _all_kept(record, request):
    return repr(record.entries(request.name)) + repr(
        [vars(e) for e in record.entries(request.name)]
    )


def test_rule_23_the_token_is_never_kept_in_the_entry_or_said_in_the_answer(
    portfolio, work_record, checker, asked, caplog
):
    caplog.set_level(logging.DEBUG)
    request = asked()
    answer = add_a_request(work_record, checker, portfolio, request)
    assert answer.taken is Taken.STORED
    secret = request.token.reveal()
    assert secret not in _all_kept(work_record, request)
    assert secret not in repr(answer)
    assert secret not in repr(request)
    assert secret not in caplog.text


def test_rule_23_the_token_is_kept_nowhere_in_the_database(
    portfolio, postgres_work_record, database, checker, asked
):
    request = asked()
    assert add_a_request(postgres_work_record, checker, portfolio, request).taken is Taken.STORED
    rows = database.rows(request.name)
    assert len(rows) == 1
    assert request.token.reveal() not in repr(rows)


@pytest.mark.parametrize("checker", [Raises(), SaysCouldntCheck()], ids=["raises", "says"])
def test_rule_23_a_checkers_words_never_repeat_the_token(
    portfolio, work_record, asked, checker, caplog
):
    caplog.set_level(logging.DEBUG)
    request = asked()
    answer = add_a_request(work_record, checker, portfolio, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert request.token.reveal() not in repr(answer)
    assert request.token.reveal() not in caplog.text
    assert work_record.entries(request.name) == ()


@pytest.mark.parametrize(("kind", "value"), SECRET_SAMPLES, ids=[k for k, _ in SECRET_SAMPLES])
def test_rule_23_a_secrets_shape_in_the_text_or_the_name_is_refused_and_never_repeated(
    portfolio, work_spy, checker, asked, caplog, kind, value
):
    caplog.set_level(logging.DEBUG)
    for request in (asked(text=f"Use {value} to log in."), asked(name=f"request {value}")):
        answer = add_a_request(work_spy, checker, portfolio, request)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.A_SECRET
        assert kind in answer.reason
        assert value not in repr(answer)
    assert value not in caplog.text
    assert work_spy.calls == []


def test_rule_23_a_request_that_holds_its_own_login_token_is_refused_and_never_repeated(
    portfolio, work_spy, checker, asked
):
    """A name that holds the token is over the key's cap too, which is checked first."""
    request = asked()
    secret = request.token.reveal()
    for holding, refusal in (
        (asked(text=f"My token is {secret}"), Refusal.A_SECRET),
        (asked(name=f"request {secret}"), Refusal.CANT_BE_KEPT),
    ):
        answer = add_a_request(work_spy, checker, portfolio, holding)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is refusal
        assert secret not in repr(answer)
    assert work_spy.calls == []
