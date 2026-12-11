"""Rule 30, the login token's part: the token and the published keys are checked before use, and
so is the sign-in check's reply: its `nonce`, `sub`, and `exp`.

A token that isn't well formed is refused. Keys that can't be fetched, or aren't the documented
shape, give couldn't check, never who it is and never refused (D-106): nothing is recorded.
"""

import base64
import json

import jwt
import pytest
from jwt.algorithms import RSAAlgorithm

from sds.identity_and_secrets.login_tokens import Checked, Refusal, SignedIn, SignInRefusal
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.conftest import NONCE, RSA_KEY_ID, keys_reply


@pytest.mark.parametrize(
    "text",
    ["not-a-token", "a.b", "a.b.c.d", "!!.??.**", "e30.e30.", "bm90IGpzb24.e30.e30"],
)
def test_rule_30_a_token_that_isnt_well_formed_is_refused(checker, text):
    answer = checker.check(SecretValue(text))
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is Refusal.NOT_A_TOKEN


def test_rule_30_a_header_nested_too_deep_to_read_is_refused_without_a_fetch(checker, keys_sender):
    deep = base64.urlsafe_b64encode(b"[" * 100_000 + b"]" * 100_000).rstrip(b"=").decode()
    answer = checker.check(SecretValue(f"{deep}.e30.e30"))
    assert answer.refusal is Refusal.NOT_A_TOKEN
    assert keys_sender.sent == []


@pytest.mark.parametrize("text", ["\udc80.e30.e30", "\u00e9.e30.e30", "e30.e30.\u00e9"])
def test_rule_30_a_token_that_isnt_ascii_is_refused_without_a_fetch(checker, keys_sender, text):
    answer = checker.check(SecretValue(text))
    assert answer.refusal is Refusal.NOT_A_TOKEN
    assert keys_sender.sent == []


def test_rule_30_reading_a_header_that_errors_gives_couldnt_check(
    checker, login_service, keys_sender, monkeypatch
):
    token = login_service.token()

    def fails(*_args, **_kwargs):
        raise RuntimeError(f"the library failed on {token.reveal()}")

    monkeypatch.setattr(jwt, "get_unverified_header", fails)
    answer = checker.check(token)
    assert answer.answer is Checked.COULDNT_CHECK
    assert "RuntimeError" in answer.reason
    assert "the library failed" not in answer.reason
    assert token.reveal() not in answer.reason
    assert keys_sender.sent == []


def test_rule_30_a_header_without_a_key_id_is_refused(checker, login_service):
    token = jwt.encode(login_service.claims(), login_service.rsa_key, algorithm="RS256")
    answer = checker.check(SecretValue(token))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


def test_rule_30_a_claim_of_the_wrong_type_is_refused(checker, login_service):
    answer = checker.check(login_service.token(login_service.claims(exp="tomorrow")))
    assert answer.answer is Checked.REFUSED


@pytest.mark.parametrize(
    "reply",
    [
        OSError("no route to the login service"),
        TimeoutError("timed out"),
        Reply(503, b""),
        Reply(404, b""),
        Reply(500, b"{}"),
        Reply(302, b""),
    ],
)
def test_rule_30_keys_that_cant_be_fetched_give_couldnt_check(
    checker, login_service, keys_sender, reply
):
    keys_sender.reply = reply
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.reason.strip()


def _published_with(login_service, **changed):
    published = login_service.published()
    published["keys"][0] = {**published["keys"][0], **changed}
    return published


def _malformed(login_service):
    rsa_key = login_service.published()["keys"][0]
    return {
        "not JSON": b"<html>keys</html>",
        "not text": b"\xff\xfe",
        "an empty object": b"{}",
        "a list": b"[]",
        "keys not a list": json.dumps({"keys": {"a": 1}}).encode(),
        "no keys": json.dumps({"keys": []}).encode(),
        "a key not an object": json.dumps({"keys": ["a key"]}).encode(),
        "a shared-secret key": json.dumps(
            {"keys": [{"kty": "oct", "kid": RSA_KEY_ID, "k": "bWFkZS11cA"}]}
        ).encode(),
        "an unknown key type": json.dumps({"keys": [{**rsa_key, "kty": "OKP"}]}).encode(),
        "an off-list algorithm": json.dumps(_published_with(login_service, alg="HS256")).encode(),
        "an algorithm for another type": json.dumps(
            _published_with(login_service, alg="ES256")
        ).encode(),
        "a curve off the list": json.dumps(
            {"keys": [{**login_service.published()["keys"][1], "crv": "P-384"}]}
        ).encode(),
        "a key for encryption": json.dumps(_published_with(login_service, use="enc")).encode(),
        "a private part": json.dumps(_published_with(login_service, d="bWFkZS11cA")).encode(),
        "no key id": json.dumps(
            {"keys": [{k: v for k, v in rsa_key.items() if k != "kid"}]}
        ).encode(),
        "a key id twice": json.dumps({"keys": [rsa_key, rsa_key]}).encode(),
        "a key that doesn't parse": json.dumps(
            {"keys": [{k: v for k, v in rsa_key.items() if k != "e"}]}
        ).encode(),
        "an RSA key too short to trust": json.dumps(
            {
                "keys": [
                    {
                        **RSAAlgorithm.to_jwk(login_service.short_key.public_key(), as_dict=True),
                        "kid": "k",
                    }
                ]
            }
        ).encode(),
    }


@pytest.mark.parametrize(
    "case",
    [
        "not JSON",
        "not text",
        "an empty object",
        "a list",
        "keys not a list",
        "no keys",
        "a key not an object",
        "a shared-secret key",
        "an unknown key type",
        "an off-list algorithm",
        "an algorithm for another type",
        "a curve off the list",
        "a key for encryption",
        "a private part",
        "no key id",
        "a key id twice",
        "a key that doesn't parse",
        "an RSA key too short to trust",
    ],
)
def test_rule_30_keys_of_the_wrong_shape_give_couldnt_check(
    checker, login_service, keys_sender, case
):
    keys_sender.reply = Reply(200, _malformed(login_service)[case])
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.actor is None and answer.refusal is None


def test_rule_30_a_check_that_errors_gives_couldnt_check(checker, login_service, monkeypatch):
    def fails(*_args, **_kwargs):
        raise RuntimeError("the library failed")

    monkeypatch.setattr(jwt, "decode", fails)
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert "RuntimeError" in answer.reason
    assert "the library failed" not in answer.reason


def test_rule_30_keys_of_the_documented_shape_are_used(checker, login_service, keys_sender):
    keys_sender.reply = keys_reply(login_service.published())
    assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS


# The sign-in check's part: the login service's reply to a sign-in is checked before it's used.
@pytest.mark.parametrize("nonce", [None, 7, ["n"], "", "another-sign-in"])
def test_rule_30_a_nonce_claim_not_this_sign_ins_is_refused(sign_in_checker, login_service, nonce):
    token = login_service.token(login_service.claims(nonce=nonce))
    answer = sign_in_checker.check(token, nonce=NONCE)
    assert answer.answer is SignedIn.REFUSED
    assert answer.refusal is SignInRefusal.NOT_THIS_SIGN_IN


@pytest.mark.parametrize("sub", [None, 7, {"login": "x"}, "", " "])
def test_rule_30_a_subject_that_isnt_text_naming_a_login_is_refused(
    sign_in_checker, login_service, sub
):
    token = login_service.token(login_service.claims(nonce=NONCE, sub=sub))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is SignInRefusal.NAMES_NO_LOGIN


@pytest.mark.parametrize("exp", [float(2**40), True, "tomorrow"])
def test_rule_30_an_expiry_that_isnt_a_whole_number_is_refused(sign_in_checker, login_service, exp):
    token = login_service.token(login_service.claims(nonce=NONCE, exp=exp))
    answer = sign_in_checker.check(token, nonce=NONCE)
    assert answer.answer is SignedIn.REFUSED
    assert answer.expires_at is None


def test_rule_30_a_good_reply_gives_the_expiry_as_a_whole_number(sign_in_checker, login_service):
    claims = login_service.claims(nonce=NONCE)
    answer = sign_in_checker.check(login_service.token(claims), nonce=NONCE)
    assert answer.answer is SignedIn.SIGNED_IN
    assert type(answer.expires_at) is int and answer.expires_at == claims["exp"]


def test_rule_30_a_keys_reply_naming_a_key_twice_gives_couldnt_check(
    checker, login_service, keys_sender
):
    listed = json.dumps(login_service.published()["keys"])
    keys_sender.reply = Reply(200, f'{{"keys": {listed}, "keys": {listed}}}'.encode())
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.reason == "the keys reply isn't a JSON object"


def test_rule_30_a_keys_reply_holding_nan_gives_couldnt_check(checker, login_service, keys_sender):
    listed = json.dumps(login_service.published()["keys"])
    keys_sender.reply = Reply(200, f'{{"keys": {listed}, "max_age": NaN}}'.encode())
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.reason == "the keys reply isn't a JSON object"
