"""Rule 31, the add-an-acceptance path's part: an acceptance is tied to the proven identity of the
person who gave it, and the record says it's a person's. A token the checker doesn't prove adds
nothing, and a person's acceptance is never recorded as a machine's (D-132)."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, NotAccepted
from sds.release.add_an_acceptance import Acceptance


@pytest.mark.parametrize("answer", Acceptance)
def test_rule_31_the_answer_is_recorded_as_a_persons(waiting, accept, answer):
    assert accept(answer=answer) == STORED
    [entry] = waiting.of(Accepted) + waiting.of(NotAccepted)
    assert entry.by.kind is ActorKind.PERSON_AT_THE_CLIENT
    assert waiting.of(AcceptedByCheck) == []


@pytest.mark.parametrize("answer", Acceptance)
def test_rule_31_a_token_the_checker_doesnt_prove_adds_nothing(waiting, accept, answer):
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    assert accept(answer=answer, token=unknown).refusal is Refusal.LOGIN_REFUSED
    assert waiting.of(Accepted) + waiting.of(NotAccepted) == []
