"""Rule 30, the "add an answer" path's part: what arrives is checked before it's used, and a wrong
field is refused by name, never by its value."""

from datetime import datetime

import pytest

from sds.decide.add_an_answer import add_an_answer
from sds.identity_and_secrets.values import fingerprint_of
from sds.intake.add_a_request import REQUEST_TEXT_BYTES
from sds.intake.answers import Refusal, Taken
from sds.intake.keeping import KEY_TEXT_BYTES
from sds.orchestrator.entries import Answered
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION


def test_rule_30_what_isnt_an_answer_is_refused(at_decide, checker):
    found = add_an_answer(at_decide.record, checker, {"work": at_decide.work})
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert "dict" in found.reason


def test_rule_30_a_token_that_isnt_a_secrets_value_is_refused(at_decide, answer, arrival):
    found = answer(arrival(token="a token"))
    assert found.refusal is Refusal.NOT_AN_ANSWER
    assert "a token" not in found.reason


@pytest.mark.parametrize(
    ("field", "value", "refusal", "said"),
    [
        ("work", "", Refusal.NOT_AN_ANSWER, "its name"),
        ("work", "   ", Refusal.NOT_AN_ANSWER, "its name"),
        ("work", 7, Refusal.NOT_AN_ANSWER, "its name"),
        ("work", "w" * (KEY_TEXT_BYTES + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "é" * (KEY_TEXT_BYTES // 2 + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\x00", Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\ud800", Refusal.CANT_BE_KEPT, "its name"),
        ("number", 0, Refusal.NOT_AN_ANSWER, "its number"),
        ("number", -1, Refusal.NOT_AN_ANSWER, "its number"),
        ("number", True, Refusal.NOT_AN_ANSWER, "its number"),
        ("number", "1", Refusal.NOT_AN_ANSWER, "its number"),
        ("number", 1.0, Refusal.NOT_AN_ANSWER, "its number"),
        ("number", 2**63, Refusal.NOT_AN_ANSWER, "its number"),
        pytest.param("number", 10**5000, Refusal.NOT_AN_ANSWER, "its number", id="number-huge"),
        ("fingerprint", str(fingerprint(VERSION)), Refusal.NOT_AN_ANSWER, "its fingerprint"),
        ("fingerprint", None, Refusal.NOT_AN_ANSWER, "its fingerprint"),
        ("answer", "approve", Refusal.NOT_AN_ANSWER, "its answer"),
        ("answer", None, Refusal.NOT_AN_ANSWER, "its answer"),
        ("reason", "", Refusal.NOT_AN_ANSWER, "its reason"),
        ("reason", " \n ", Refusal.NOT_AN_ANSWER, "its reason"),
        ("reason", 7, Refusal.NOT_AN_ANSWER, "its reason"),
        ("reason", "r" * (REQUEST_TEXT_BYTES + 1), Refusal.CANT_BE_KEPT, "its reason"),
        ("reason", "a reason\x00", Refusal.CANT_BE_KEPT, "its reason"),
        ("reason", "a reason\ud800", Refusal.CANT_BE_KEPT, "its reason"),
        ("at", datetime(2026, 1, 1), Refusal.NOT_AN_ANSWER, "its time"),
        ("at", "2026-01-01", Refusal.NOT_AN_ANSWER, "its time"),
    ],
)
def test_rule_30_a_wrong_field_is_refused_by_name(
    at_decide, answer, arrival, field, value, refusal, said
):
    found = answer(arrival(**{field: value}))
    assert found.taken is Taken.REFUSED
    assert found.refusal is refusal
    assert said in found.reason
    assert at_decide.of(Answered) == []


def test_rule_30_a_reason_at_its_cap_is_stored(at_decide, answer, arrival):
    found = answer(arrival(reason="r" * REQUEST_TEXT_BYTES))
    assert found.taken is Taken.STORED


def test_rule_30_a_name_is_used_as_it_arrived_and_never_trimmed(at_decide, answer, arrival):
    found = answer(arrival(work=f" {at_decide.work}"))
    assert found.refusal is Refusal.NO_SUCH_WORK
    assert at_decide.of(Answered) == []


def test_rule_30_a_fingerprint_that_isnt_the_stored_versions_is_refused(at_decide, answer, arrival):
    found = answer(arrival(fingerprint=fingerprint_of("another version")))
    assert found.refusal is Refusal.NOT_THE_VERSION
    assert at_decide.of(Answered) == []
