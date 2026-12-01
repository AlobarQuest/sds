"""Rule 31, this area's part: an answer is tied to a proven identity, a machine's or a person's.

A machine caller is identified as a machine's, never as a person's: a person's kind can't be listed
as a machine caller.

The login token's part: a person's answer is tied to a proven identity. The instance proves it
from the client's signed login token, by D-106's four checks: signed by the login service against
the keys it publishes, made for this Change Manager, naming the one login, and not expired. Each
check is required; failing any one refuses, naming which.
"""

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization

from sds.identity_and_secrets.login_tokens import Checked, Refusal
from sds.identity_and_secrets.machine_callers import MachineCallers, MachineCredential
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    EC_KEY_ID,
    ISSUER,
    LOGIN,
    RSA_KEY_ID,
    by_hand,
)

MACHINE_CALLERS = [ActorKind.INSTANCE, ActorKind.MODULE]


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind not in MACHINE_CALLERS])
def test_rule_31_only_an_instance_or_a_module_is_a_machine_caller(held, kind):
    with pytest.raises(ValueError, match="machine caller"):
        MachineCredential(held.fingerprint, Actor(kind, "someone"))


@pytest.mark.parametrize("kind", MACHINE_CALLERS)
def test_rule_31_an_instance_and_a_module_are_machine_callers(held, kind):
    actor = Actor(kind, "something")
    callers = MachineCallers([MachineCredential(held.fingerprint, actor)])
    assert callers.actor_for(held.reveal()).kind is kind


@pytest.mark.parametrize(
    "listed",
    [[(fingerprint_of("made-up-value"), Actor(kind, "someone"))] for kind in ActorKind],
)
def test_rule_31_a_list_holds_only_machine_credentials(listed):
    with pytest.raises(ValueError, match="machine credentials"):
        MachineCallers(listed)


def test_rule_31_a_token_that_passes_every_check_is_the_one_login(checker, login_service):
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.WHO_IT_IS
    assert answer.actor.name == LOGIN


def test_rule_31_a_token_signed_with_an_allowed_curve_key_is_accepted(checker, login_service):
    answer = checker.check(login_service.token(algorithm="ES256"))
    assert answer.answer is Checked.WHO_IT_IS


def test_rule_31_a_token_signed_by_a_key_the_service_doesnt_publish_is_refused(
    checker, login_service
):
    forged = jwt.encode(
        login_service.claims(),
        login_service.stranger_key,
        algorithm="RS256",
        headers={"kid": RSA_KEY_ID},
    )
    answer = checker.check(SecretValue(forged))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_31_a_token_whose_key_id_isnt_published_is_refused(checker, login_service):
    answer = checker.check(login_service.token(kid="a-key-id-nobody-published"))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_31_a_token_naming_a_key_of_another_algorithm_is_refused(checker, login_service):
    # Signed with the RSA key, but naming the published curve key: the key decides the algorithm.
    answer = checker.check(login_service.token(kid=EC_KEY_ID))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_31_a_token_from_another_issuer_is_refused(checker, login_service):
    claims = login_service.claims(iss="https://login.example.test/application/o/another/")
    answer = checker.check(login_service.token(claims))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_31_a_token_for_another_change_manager_is_refused(checker, login_service):
    answer = checker.check(login_service.token(login_service.claims(aud="another-client")))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_FOR_THIS_CHANGE_MANAGER


def test_rule_31_a_token_for_several_audiences_is_refused(checker, login_service):
    claims = login_service.claims(aud=[AUDIENCE, "another-client"])
    answer = checker.check(login_service.token(claims))
    assert answer.refusal is Refusal.NOT_FOR_THIS_CHANGE_MANAGER


def test_rule_31_a_token_naming_another_login_is_refused(checker, login_service):
    answer = checker.check(login_service.token(login_service.claims(sub="another-login")))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_THE_LOGIN


def test_rule_31_an_expired_token_is_refused(checker, login_service):
    claims = login_service.claims(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200)
    answer = checker.check(login_service.token(claims))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.OUT_OF_ITS_TIME


def test_rule_31_a_token_not_valid_yet_is_refused(checker, login_service):
    claims = login_service.claims(nbf=int(time.time()) + 3600)
    answer = checker.check(login_service.token(claims))
    assert answer.refusal is Refusal.OUT_OF_ITS_TIME


@pytest.mark.parametrize(
    ("claim", "refusal"),
    [
        ("iss", Refusal.NOT_SIGNED_BY_THE_SERVICE),
        ("aud", Refusal.NOT_FOR_THIS_CHANGE_MANAGER),
        ("sub", Refusal.NOT_THE_LOGIN),
        ("exp", Refusal.OUT_OF_ITS_TIME),
    ],
)
def test_rule_31_a_token_missing_a_required_claim_is_refused(
    checker, login_service, claim, refusal
):
    answer = checker.check(login_service.token(login_service.claims(**{claim: None})))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is refusal


def test_rule_31_an_unsigned_token_is_refused_before_any_keys_are_fetched(
    checker, login_service, keys_sender
):
    token = by_hand({"alg": "none", "kid": RSA_KEY_ID}, login_service.claims(), b"")
    answer = checker.check(token)
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
    assert keys_sender.sent == []


def test_rule_31_an_hmac_token_keyed_with_the_published_key_is_refused(
    checker, login_service, keys_sender
):
    public = login_service.rsa_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    token = by_hand({"alg": "HS256", "kid": RSA_KEY_ID}, login_service.claims(), public)
    answer = checker.check(token)
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
    assert keys_sender.sent == []


@pytest.mark.parametrize("algorithm", ["HS256", "HS384", "HS512", "none", "None", "PS256", "ES384"])
def test_rule_31_an_algorithm_off_the_allowlist_is_refused_without_a_fetch(
    checker, login_service, keys_sender, algorithm
):
    token = by_hand({"alg": algorithm, "kid": RSA_KEY_ID}, login_service.claims(), b"made-up")
    answer = checker.check(token)
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
    assert keys_sender.sent == []


def test_rule_31_a_token_with_a_changed_claim_is_refused(checker, login_service):
    header, _claims, signature = login_service.token().reveal().split(".")
    other = login_service.token(login_service.claims(sub="another-login")).reveal().split(".")[1]
    answer = checker.check(SecretValue(f"{header}.{other}.{signature}"))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_31_the_issuer_compared_is_the_configured_one_exactly(checker, login_service):
    claims = login_service.claims(iss=ISSUER.rstrip("/"))
    answer = checker.check(login_service.token(claims))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
