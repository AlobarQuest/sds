"""Rule 23 at the "something happened" door: a fact that holds a secret's shape is refused.

Neither the answer nor a log repeats what it held. Each value is built when the test runs.
"""

import logging
from dataclasses import replace

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import something_happened
from sds.record.secret_samples import SECRET_SAMPLES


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
        answer = something_happened(spy, portfolio, fact)
        assert answer.taken is Taken.REFUSED, where
        assert answer.refusal is Refusal.A_SECRET, where
        assert kind in answer.reason, where
        assert value not in repr(answer), where
    assert value not in caplog.text
    assert spy.calls == []


def test_rule_23_a_secret_is_refused_whatever_the_members_list_says(spy, reported):
    """A member the list doesn't hold, or a list that can't be read, never names the secret."""
    _, value = SECRET_SAMPLES[2]
    fact = reported(member=replace(reported().member, name=value))
    for members in (None, "a list"):
        answer = something_happened(spy, members, fact)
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
    answer = something_happened(_Unscreened(), portfolio, reported(happened="private words"))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "RuntimeError" in answer.reason
    assert "private words" not in repr(answer)
