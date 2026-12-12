"""Rule 26, the launch asks' part: another part that asks to start or remove a launch gets back
only the answer, which offers no public attribute or method that gives the landlord credential."""

import pytest

from sds.identity_and_secrets.landlord_launch import Remove, RemoveAnswer, Start, StartAnswer
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL


def _offers_no_credential(answer, kind) -> None:
    public = {name for name in dir(answer) if not name.startswith("_")}
    assert set(kind.__dataclass_fields__) == public
    for name in public:
        assert CREDENTIAL not in repr(getattr(answer, name))


def test_rule_26_a_start_answer_offers_nothing_that_gives_the_credential(start):
    answer = start()
    assert answer.answer is Start.STARTED
    assert set(StartAnswer.__dataclass_fields__) == {
        "answer",
        "launch",
        "expires_at",
        "refusal",
        "reason",
    }
    _offers_no_credential(answer, StartAnswer)


@pytest.mark.usefixtures("started")
def test_rule_26_a_remove_answer_offers_nothing_that_gives_the_credential(remove):
    answer = remove()
    assert answer.answer is Remove.REMOVED
    assert set(RemoveAnswer.__dataclass_fields__) == {"answer", "launch", "refusal", "reason"}
    _offers_no_credential(answer, RemoveAnswer)
