"""A stage's fact says, in one place, that it couldn't be read."""

import pytest

from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, KIND_FACTS, KindFact


@pytest.mark.parametrize("fact", KIND_FACTS, ids=lambda fact: fact.name)
def test_unread_names_the_stage_and_the_fact(fact: KindFact) -> None:
    assert fact.unread == f"{fact.stage.value}'s {fact.name} couldn't be read"


def test_the_door_unread_is_intakes() -> None:
    assert DOOR.unread == "Intake's door couldn't be read"


def test_approved_by_unread_is_decides() -> None:
    assert APPROVED_BY.unread == "Decide's approved by couldn't be read"
