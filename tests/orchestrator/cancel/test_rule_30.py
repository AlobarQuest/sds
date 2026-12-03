"""Rule 30, the "cancel my work" path's part: what arrives is checked before it's used, and a wrong
field is refused by name, never by its value."""

from datetime import datetime

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.keeping import KEY_TEXT_BYTES
from sds.orchestrator.cancel_my_work import cancel_my_work
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage


def test_rule_30_what_isnt_a_cancel_is_refused(flow, checker):
    answer = cancel_my_work(flow.record, checker, {"work": flow.work})
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert "dict" in answer.reason


def test_rule_30_a_token_that_isnt_a_secrets_value_is_refused(flow, cancel, arrival):
    answer = cancel(arrival(token="a token"))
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
    flow, cancel, arrival, field, value, refusal, said
):
    flow.run_to(Stage.MAKE)
    answer = cancel(arrival(**{field: value}))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert said in answer.reason
    assert flow.of(Cancelled) == []


def test_rule_30_a_name_is_used_as_it_arrived_and_never_trimmed(flow, cancel, arrival):
    flow.run_to(Stage.MAKE)
    answer = cancel(arrival(work=f" {flow.work}"))
    assert answer.refusal is Refusal.NO_SUCH_WORK
    assert flow.of(Cancelled) == []
