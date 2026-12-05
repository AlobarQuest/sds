"""A checker names the person it checks for, one of the people, when it's built (D-128)."""

from typing import Any

import pytest

from sds.identity_and_secrets.login_tokens import CheckerRefusedError, LoginTokenChecker
from sds.orchestrator.actors import PEOPLE, Actor, ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN

PARTS = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE, "login": LOGIN}
NOT_PEOPLE = [kind for kind in ActorKind if kind not in PEOPLE]


@pytest.mark.parametrize(
    "person", [*NOT_PEOPLE, "the Warden", ActorKind.WARDEN.value, None, [ActorKind.WARDEN]]
)
def test_a_checker_for_anyone_but_a_person_is_refused_when_its_built(outbound, person):
    anyone: Any = person
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(**PARTS, person=anyone, outbound=outbound)
    assert refusal.value.part is None
    assert repr(person) not in str(refusal.value)


def test_a_checker_names_the_person_it_checks_for(outbound):
    build: Any = LoginTokenChecker
    with pytest.raises(TypeError):
        build(**PARTS, outbound=outbound)


@pytest.mark.parametrize("person", [ActorKind.PERSON_AT_THE_CLIENT, ActorKind.WARDEN])
def test_the_checker_names_the_kind_it_was_built_for(outbound, login_service, person):
    checker = LoginTokenChecker(**PARTS, person=person, outbound=outbound)
    assert checker.check(login_service.token()).actor == Actor(person, LOGIN)
