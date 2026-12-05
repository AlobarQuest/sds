"""Rule 7, the login token's part: only the client approves the client's work.

The checker accepts the client's one login and no one else: not another person at the login
service, not the Warden, and never as any kind of actor but a person at the client.
"""

import pytest

from sds.identity_and_secrets.login_tokens import Checked, LoginTokenChecker, Refusal
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN


@pytest.mark.parametrize("someone", ["the-warden", "another-person", LOGIN.upper(), f"{LOGIN} "])
def test_rule_7_a_login_other_than_the_clients_one_is_refused(checker, login_service, someone):
    answer = checker.check(login_service.token(login_service.claims(sub=someone)))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_THE_LOGIN


def test_rule_7_the_one_who_is_accepted_is_a_person_at_the_client(checker, login_service):
    answer = checker.check(login_service.token())
    assert answer.actor.kind is ActorKind.PERSON_AT_THE_CLIENT


def test_rule_7_the_one_login_is_given_when_the_checker_is_built(outbound, login_service):
    other = LoginTokenChecker(
        issuer=ISSUER,
        keys_address=KEYS_ADDRESS,
        audience=AUDIENCE,
        login="another-person",
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=outbound,
    )
    assert other.check(login_service.token()).refusal is Refusal.NOT_THE_LOGIN
    claims = login_service.claims(sub="another-person")
    assert other.check(login_service.token(claims)).answer is Checked.WHO_IT_IS
