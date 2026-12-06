"""Rule 30, the add-an-acceptance path's part: everything that arrives is checked before it's used.
The token comes first, before any field is read; then the caps, each field whole, the characters
the record can't keep, the token held in a text, and the record's own secret screen; and only then
the record (D-132)."""

import secrets
from datetime import datetime

import pytest

from sds.decide.add_an_answer import LARGEST_NUMBER
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal
from sds.intake.keeping import KEY_TEXT_BYTES, REQUEST_TEXT_BYTES
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.entries import Accepted, Answer, NotAccepted
from sds.record.secret_samples import SECRET_SAMPLES
from sds.release.add_an_acceptance import Acceptance, add_an_acceptance
from tests.release.acceptance.conftest import (
    RaisesOnRead,
    Spy,
    is_cant_accept,
)


def answers(flow):
    return flow.of(Accepted) + flow.of(NotAccepted)


# Its order.


@pytest.mark.parametrize("arrived", [None, "an acceptance", {"work": "w"}])
def test_rule_30_what_isnt_an_acceptance_is_refused_before_the_record_is_read(
    flow, checker, arrived
):
    found = add_an_acceptance(RaisesOnRead(), checker, arrived)
    assert found.refusal is Refusal.NOT_AN_ANSWER


def test_rule_30_a_token_that_isnt_a_secrets_value_is_refused(flow, checker, arrival):
    found = add_an_acceptance(RaisesOnRead(), checker, arrival(token="a token"))
    assert found.refusal is Refusal.NOT_AN_ANSWER


@pytest.mark.parametrize(
    "changes",
    [{}, {"round": True, "work": "", "answer": "approve", "reason": 3}],
    ids=["whole", "every field wrong"],
)
def test_rule_30_the_token_is_checked_before_anything_else_is_read(flow, accept, changes):
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    found = accept(record=RaisesOnRead(), token=unknown, **changes)
    assert found.refusal is Refusal.LOGIN_REFUSED


def test_rule_30_the_fields_are_checked_before_the_record_is_read(waiting, accept):
    spy = Spy(waiting.record)
    found = accept(record=spy, round=0)
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert spy.calls == []


def test_rule_30_the_record_is_read_before_the_acceptance_is_added_and_after(waiting, accept):
    spy = Spy(waiting.record)
    assert accept(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


# Each field.


NOT_WHOLE = {
    "a round that's true": {"round": True},
    "a round as text": {"round": "1"},
    "round 0": {"round": 0},
    "a round over the largest": {"round": LARGEST_NUMBER + 1},
    "no round": {"round": None},
    "approve": {"answer": Answer.APPROVE},
    "accept as text": {"answer": "accept"},
    "a reason with accept": {"reason": "it's right"},
    "a blank reason": {"answer": Acceptance.NOT_ACCEPT, "reason": "  "},
    "an empty reason": {"answer": Acceptance.NOT_ACCEPT, "reason": ""},
    "a reason that isn't text": {"answer": Acceptance.NOT_ACCEPT, "reason": 3},
    "a blank name": {"work": " "},
    "a name that isn't text": {"work": 7},
    "a time with no zone": {"at": datetime(2026, 1, 1)},
    "a time that isn't one": {"at": "2026-01-01"},
}


@pytest.mark.parametrize("changes", NOT_WHOLE.values(), ids=NOT_WHOLE.keys())
def test_rule_30_a_field_that_isnt_whole_is_refused_and_adds_nothing(waiting, accept, changes):
    found = accept(**changes)
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert answers(waiting) == []


def test_rule_30_the_largest_round_is_whole(waiting, accept):
    is_cant_accept(accept(round=LARGEST_NUMBER), CantAccept.NOT_THIS_ROUND)


CANT_BE_KEPT = {
    "a name over its cap": {"work": "w" * (KEY_TEXT_BYTES + 1)},
    "a reason over its cap": {"reason": "r" * (REQUEST_TEXT_BYTES + 1)},
    "a NUL in the reason": {"reason": "a NUL \x00 here"},
    "half a pair in the reason": {"reason": "half \ud83d a pair"},
    "a NUL in the name": {"work": "a NUL \x00 here"},
}


@pytest.mark.parametrize("changes", CANT_BE_KEPT.values(), ids=CANT_BE_KEPT.keys())
def test_rule_30_what_the_record_cant_keep_is_refused(waiting, accept, changes):
    found = accept(answer=Acceptance.NOT_ACCEPT, **changes)
    assert found.refusal is Refusal.CANT_BE_KEPT
    assert answers(waiting) == []


def test_rule_30_a_reason_over_its_cap_is_refused_even_with_accept(waiting, accept):
    """The caps come before the fields are read whole."""
    found = accept(reason="r" * (REQUEST_TEXT_BYTES + 1))
    assert found.refusal is Refusal.CANT_BE_KEPT


@pytest.mark.parametrize("field", ["work", "reason"])
def test_rule_30_a_field_that_holds_the_token_is_refused(waiting, accept, token, field):
    found = accept(answer=Acceptance.NOT_ACCEPT, **{field: f"text {token.reveal()}"})
    assert found.refusal is Refusal.A_SECRET
    assert token.reveal() not in repr(found)
    assert answers(waiting) == []


@pytest.mark.parametrize(
    ("kind", "value"), SECRET_SAMPLES, ids=[kind for kind, _ in SECRET_SAMPLES]
)
def test_rule_30_a_reason_with_a_secrets_shape_is_refused_by_the_screen(
    waiting, accept, kind, value
):
    found = accept(answer=Acceptance.NOT_ACCEPT, reason=f"because {value}")
    assert found.refusal is Refusal.A_SECRET
    assert kind in found.reason
    assert value not in repr(found)
    assert answers(waiting) == []


def test_rule_30_a_clean_reason_passes_the_screen(waiting, accept):
    assert accept(answer=Acceptance.NOT_ACCEPT, reason="because the totals are wrong") == STORED
