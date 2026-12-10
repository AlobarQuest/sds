"""Rule 30, the Warden's close: what arrives is checked before it's used, and a wrong field is
refused by name, never by its value."""

from datetime import datetime

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.keeping import KEY_TEXT_BYTES
from sds.orchestrator.close_the_work import close_the_work
from sds.orchestrator.entries import Closed


def test_rule_30_what_isnt_a_close_is_refused(flow, checker):
    answer = close_the_work(flow.record, checker, {"work": flow.work}, limits=flow.limits)
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert "dict" in answer.reason


def test_rule_30_a_token_that_isnt_a_secrets_value_is_refused(flow, close, arrival):
    answer = close(arrival(token="a token"))
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert "a token" not in answer.reason


@pytest.mark.parametrize(
    ("field", "value", "refusal", "said"),
    [
        ("work", "", Refusal.NOT_A_REQUEST, "its name"),
        ("work", "   ", Refusal.NOT_A_REQUEST, "its name"),
        ("work", 7, Refusal.NOT_A_REQUEST, "its name"),
        ("work", "w" * (KEY_TEXT_BYTES + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "é" * (KEY_TEXT_BYTES // 2 + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\x00", Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\ud800", Refusal.CANT_BE_KEPT, "its name"),
        ("at", datetime(2026, 1, 1), Refusal.NOT_A_REQUEST, "its time"),
        ("at", "2026-01-01", Refusal.NOT_A_REQUEST, "its time"),
    ],
)
def test_rule_30_a_wrong_field_is_refused_by_name(
    flow, came, close, arrival, field, value, refusal, said
):
    answer = close(arrival(**{field: value}))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert said in answer.reason
    assert flow.of(Closed) == []


def test_rule_30_a_name_is_used_as_it_arrived_and_never_trimmed(flow, came, close, arrival):
    answer = close(arrival(work=f" {flow.work}"))
    assert answer.refusal is Refusal.NO_SUCH_WORK
    assert flow.of(Closed) == []
