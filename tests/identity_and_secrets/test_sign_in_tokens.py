"""The sign-in check: Change Manager checks the login token the login service hands back, with no
login to compare it with, for the sign-in it started (its `nonce`), and keeps its expiry."""

import time
from typing import Any

import jwt
import pytest

from sds.identity_and_secrets.login_tokens import (
    LEEWAY_SECONDS,
    CheckerRefusedError,
    LoginTokenChecker,
    Part,
    Refusal,
    SignedIn,
    SignInAnswer,
    SignInRefusal,
    SignInTokenChecker,
)
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    LOGIN,
    NONCE,
    RSA_KEY_ID,
    by_hand,
    keys_reply,
)

SHARED = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE}


def _claims(login_service, **changed: object) -> dict[str, object]:
    return login_service.claims(**{"nonce": NONCE, **changed})


@pytest.mark.parametrize("algorithm", ["RS256", "ES256"])
def test_a_good_token_for_this_sign_in_is_signed_in_with_its_expiry(
    sign_in_checker, login_service, algorithm
):
    claims = _claims(login_service)
    answer = sign_in_checker.check(login_service.token(claims, algorithm=algorithm), nonce=NONCE)
    assert answer.answer is SignedIn.SIGNED_IN
    assert answer.expires_at == claims["exp"]
    assert type(answer.expires_at) is int
    assert answer.refusal is None and answer.reason == ""


@pytest.mark.parametrize("sub", [LOGIN, "any-other-login", "x"])
def test_any_subject_text_is_accepted(sign_in_checker, login_service, sub):
    token = login_service.token(_claims(login_service, sub=sub))
    assert sign_in_checker.check(token, nonce=NONCE).answer is SignedIn.SIGNED_IN


@pytest.mark.parametrize(
    "nonce",
    [None, 42, ["made-up"], {"a": 1}, True, "", "  ", "another-nonce", NONCE + " ", NONCE[:-1]],
)
def test_a_nonce_claim_for_another_sign_in_is_refused(sign_in_checker, login_service, nonce):
    token = login_service.token(_claims(login_service, nonce=nonce))
    answer = sign_in_checker.check(token, nonce=NONCE)
    assert answer.answer is SignedIn.REFUSED
    assert answer.refusal is SignInRefusal.NOT_THIS_SIGN_IN
    assert answer.expires_at is None


def test_a_nonce_claim_that_isnt_utf_8_is_refused_without_an_error(sign_in_checker, login_service):
    token = login_service.token(_claims(login_service, nonce="\udc80"))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is SignInRefusal.NOT_THIS_SIGN_IN


@pytest.mark.parametrize("nonce", [None, 42, b"made-up", "", "   ", " made-up", "made-up\n"])
def test_a_bad_given_nonce_is_refused_by_name(sign_in_checker, login_service, nonce):
    with pytest.raises(ValueError, match="nonce"):
        sign_in_checker.check(login_service.token(_claims(login_service)), nonce=nonce)


@pytest.mark.parametrize("sub", [None, 42, ["a-login"], True, "", "   "])
def test_a_token_that_names_no_login_is_refused(sign_in_checker, login_service, sub):
    token = login_service.token(_claims(login_service, sub=sub))
    answer = sign_in_checker.check(token, nonce=NONCE)
    assert answer.refusal is SignInRefusal.NAMES_NO_LOGIN


def test_a_missing_subject_is_judged_before_the_nonce(sign_in_checker, login_service):
    token = login_service.token(_claims(login_service, sub=None, nonce="another-nonce"))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is SignInRefusal.NAMES_NO_LOGIN


def test_a_blank_subject_is_judged_before_the_nonce(sign_in_checker, login_service):
    token = login_service.token(_claims(login_service, sub=" ", nonce="another-nonce"))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is SignInRefusal.NAMES_NO_LOGIN


def test_the_nonce_is_judged_before_the_expirys_type(sign_in_checker, login_service):
    claims = _claims(login_service, nonce="another-nonce", exp=time.time() + 300)
    answer = sign_in_checker.check(login_service.token(claims), nonce=NONCE)
    assert answer.refusal is SignInRefusal.NOT_THIS_SIGN_IN


def _shared_cases(login_service) -> dict[str, SecretValue]:
    now = int(time.time())
    return {
        "another audience": login_service.token(_claims(login_service, aud="another-audience")),
        "two audiences": login_service.token(_claims(login_service, aud=[AUDIENCE, "another"])),
        "another issuer": login_service.token(
            _claims(login_service, iss="https://another.example.test/")
        ),
        "a stranger's signature": SecretValue(
            jwt.encode(
                _claims(login_service),
                login_service.stranger_key,
                algorithm="RS256",
                headers={"kid": RSA_KEY_ID},
            )
        ),
        "a key id not published": login_service.token(_claims(login_service), kid="unknown"),
        "an algorithm off the list": by_hand(
            {"alg": "HS256", "kid": RSA_KEY_ID}, _claims(login_service), b"made-up"
        ),
        "no signature": by_hand({"alg": "none"}, _claims(login_service), b""),
        "the other key's algorithm": login_service.token(
            _claims(login_service), algorithm="ES256", kid=RSA_KEY_ID
        ),
        "expired": login_service.token(_claims(login_service, exp=now - LEEWAY_SECONDS - 5)),
        "not valid yet": login_service.token(_claims(login_service, nbf=now + 600)),
        "issued ahead": login_service.token(_claims(login_service, iat=now + 600)),
        "no expiry": login_service.token(_claims(login_service, exp=None)),
        "no audience": login_service.token(_claims(login_service, aud=None)),
        "no issuer": login_service.token(_claims(login_service, iss=None)),
        "not a token": SecretValue("not-a-token"),
    }


@pytest.mark.parametrize(
    "case",
    [
        "another audience",
        "two audiences",
        "another issuer",
        "a stranger's signature",
        "a key id not published",
        "an algorithm off the list",
        "no signature",
        "the other key's algorithm",
        "expired",
        "not valid yet",
        "issued ahead",
        "no expiry",
        "no audience",
        "no issuer",
        "not a token",
    ],
)
def test_a_shared_check_refuses_as_the_instances_checker_does(
    sign_in_checker, checker, login_service, case
):
    token = _shared_cases(login_service)[case]
    answer = sign_in_checker.check(token, nonce=NONCE)
    assert answer.answer is SignedIn.REFUSED
    assert isinstance(answer.refusal, Refusal)
    assert answer.refusal is checker.check(token).refusal


@pytest.mark.parametrize("exp", [True, False])
def test_an_expiry_that_is_true_or_false_is_refused_as_out_of_its_time(
    sign_in_checker, login_service, exp
):
    token = login_service.token(_claims(login_service, exp=exp))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is Refusal.OUT_OF_ITS_TIME


def test_an_expiry_that_isnt_a_whole_number_is_refused_as_out_of_its_time(
    sign_in_checker, login_service
):
    token = login_service.token(_claims(login_service, exp=time.time() + 300.5))
    assert sign_in_checker.check(token, nonce=NONCE).refusal is Refusal.OUT_OF_ITS_TIME


@pytest.mark.parametrize(
    "reply",
    [OSError("no route"), Reply(503, b""), Reply(200, b"not json"), Reply(200, b'{"keys": []}')],
)
def test_keys_that_cant_be_fetched_or_used_give_couldnt_check(
    sign_in_checker, login_service, keys_sender, reply
):
    keys_sender.reply = reply
    answer = sign_in_checker.check(login_service.token(_claims(login_service)), nonce=NONCE)
    assert answer.answer is SignedIn.COULDNT_CHECK
    assert answer.reason.strip()
    assert answer.refusal is None and answer.expires_at is None


def test_the_keys_are_fetched_from_the_one_address(sign_in_checker, login_service, keys_sender):
    keys_sender.reply = keys_reply(login_service.published())
    sign_in_checker.check(login_service.token(_claims(login_service)), nonce=NONCE)
    assert [(method, url) for method, url, _headers, _body in keys_sender.sent] == [
        ("GET", KEYS_ADDRESS)
    ]


def test_a_token_given_as_text_raises(sign_in_checker, login_service):
    text: Any = login_service.token(_claims(login_service)).reveal()
    with pytest.raises(TypeError):
        sign_in_checker.check(text, nonce=NONCE)


def _build(kind, outbound, **parts):
    if kind is LoginTokenChecker:
        return LoginTokenChecker(
            **parts, login=LOGIN, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    return SignInTokenChecker(**parts, outbound=outbound)


@pytest.mark.parametrize("kind", [LoginTokenChecker, SignInTokenChecker])
@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", "http://login.example.test/a/"),
        ("issuer", "https://login.example.test/a/../b/"),
        ("issuer", "https://LOGIN.example.test/a/"),
        ("issuer", 42),
        ("keys_address", "https://another.example.test/jwks/"),
        ("keys_address", "https://login.example.test/a/%2e%2e/jwks/"),
        ("keys_address", "https://login.example.test"),
        ("audience", ""),
        ("audience", " an-audience"),
        ("audience", None),
    ],
)
def test_both_checkers_refuse_a_bad_part_by_the_same_name(outbound, kind, part, value):
    with pytest.raises(CheckerRefusedError) as refusal:
        _build(kind, outbound, **SHARED | {part: value})
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize("kind", [LoginTokenChecker, SignInTokenChecker])
def test_both_checkers_judge_the_issuer_first(outbound, kind):
    with pytest.raises(CheckerRefusedError) as refusal:
        _build(kind, outbound, issuer="http://x/", keys_address="http://y/", audience="")
    assert refusal.value.part is Part.ISSUER


def test_the_sign_in_check_needs_the_outbound_guard():
    not_the_guard: Any = object()
    with pytest.raises(CheckerRefusedError, match="outbound guard") as refusal:
        SignInTokenChecker(**SHARED, outbound=not_the_guard)
    assert refusal.value.part is None


@pytest.mark.parametrize("extra", [{"login": LOGIN}, {"person": ActorKind.PERSON_AT_THE_CLIENT}])
def test_the_sign_in_check_is_built_without_a_login_or_a_person(outbound, extra):
    given: dict[str, Any] = SHARED | extra
    with pytest.raises(TypeError):
        SignInTokenChecker(**given, outbound=outbound)


def test_neither_checker_is_the_other():
    assert not issubclass(SignInTokenChecker, LoginTokenChecker)
    assert not issubclass(LoginTokenChecker, SignInTokenChecker)


def test_a_sign_in_refusal_is_one_of_exactly_two():
    assert {refusal.name: refusal.value for refusal in SignInRefusal} == {
        "NAMES_NO_LOGIN": "it names no login",
        "NOT_THIS_SIGN_IN": "it wasn't made for this sign-in",
    }


def test_an_answer_is_never_read_as_true_or_false(sign_in_checker, login_service):
    answer = sign_in_checker.check(login_service.token(_claims(login_service)), nonce=NONCE)
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": SignedIn.SIGNED_IN},
        {"answer": SignedIn.SIGNED_IN, "expires_at": 1.5},
        {"answer": SignedIn.SIGNED_IN, "expires_at": True},
        {"answer": SignedIn.SIGNED_IN, "expires_at": "1"},
        {"answer": SignedIn.SIGNED_IN, "expires_at": 1, "reason": "x"},
        {"answer": SignedIn.SIGNED_IN, "expires_at": 1, "refusal": Refusal.NOT_A_TOKEN},
        {"answer": SignedIn.REFUSED},
        {"answer": SignedIn.REFUSED, "refusal": Refusal.NOT_A_TOKEN, "expires_at": 1},
        {"answer": SignedIn.REFUSED, "refusal": SignInRefusal.NAMES_NO_LOGIN, "reason": "x"},
        {"answer": SignedIn.REFUSED, "refusal": "it names no login"},
        {"answer": SignedIn.COULDNT_CHECK},
        {"answer": SignedIn.COULDNT_CHECK, "reason": "  "},
        {"answer": SignedIn.COULDNT_CHECK, "reason": "x", "expires_at": 1},
        {"answer": SignedIn.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_A_TOKEN},
        {"answer": "signed in", "expires_at": 1},
        {"answer": SignedIn.COULDNT_CHECK, "reason": 42},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields):
    with pytest.raises(ValueError):
        SignInAnswer(**fields)


@pytest.mark.parametrize("refusal", [*Refusal, *SignInRefusal])
def test_a_refusals_reason_is_its_text(refusal):
    answer = SignInAnswer(SignedIn.REFUSED, refusal=refusal)
    assert answer.reason == refusal.value
    assert answer.expires_at is None


def test_signed_in_gives_its_expiry_and_no_reason():
    answer = SignInAnswer(SignedIn.SIGNED_IN, expires_at=1_900_000_000)
    assert answer.expires_at == 1_900_000_000
    assert answer.reason == "" and answer.refusal is None
