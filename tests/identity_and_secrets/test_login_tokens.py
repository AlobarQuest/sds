"""The login token checker's contract: what it's built from, and the shape of its answers."""

import time
from typing import Any

import pytest

from sds.identity_and_secrets.login_tokens import (
    LEEWAY_SECONDS,
    Checked,
    CheckerRefusedError,
    LoginTokenChecker,
    Part,
    Refusal,
    TokenAnswer,
)
from sds.identity_and_secrets.outbound import Refused
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    LOGIN,
    WatchedOutbound,
)

GOOD = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE, "login": LOGIN}


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", "http://login.example.test/application/o/made-up-change-manager/"),
        ("issuer", "https:///no-host/"),
        ("issuer", "https://login.example.test/a/?query=1"),
        ("issuer", "https://login.example.test/a/#fragment"),
        ("issuer", "https://someone@login.example.test/a/"),
        ("issuer", " https://login.example.test/a/"),
        ("issuer", 42),
        ("issuer", "https://login.example.test/a\\b/"),
        ("issuer", "https://login.example.test/a/../b/"),
        ("issuer", "https://login.example.test/a/./b/"),
        ("issuer", "https://login.example.test/a/.."),
        ("issuer", "https://login.example.test/a/%2e%2e/b/"),
        ("issuer", "https://login.example.test/a/%2E/b/"),
        ("issuer", "https://LOGIN.example.test/a/"),
        ("issuer", "https://login.example.test:8443/a/"),
        ("issuer", "https://login.example.test/a/\tb/"),
        ("issuer", "https://login.example.test/a/\rb/"),
        ("issuer", "https://login.example.test/a/\nb/"),
        ("issuer", "https://login.example.test/a/\x7fb/"),
        ("issuer", "\x01https://login.example.test/a/"),
        ("issuer", "https://login.example.test/a/?"),
        ("issuer", "https://login.example.test/a/#"),
        ("issuer", "https://login.example.test/a%0a/"),
        ("issuer", "https://login.example.test/a%00/"),
        ("issuer", "https://login.example.test/a%7F/"),
        ("issuer", "https://login.example.test/a b/"),
        ("issuer", "https://login.example.test/\u00e9/"),
        ("keys_address", "http://login.example.test/jwks/"),
        ("keys_address", "https://another.example.test/jwks/"),
        ("keys_address", "https://login.example.test:8443/jwks/"),
        ("keys_address", "https://login.example.test"),
        ("keys_address", "https://login.example.test/jwks/?format=json"),
        ("keys_address", "https://login.example.test/a/../jwks/"),
        ("keys_address", "https://LOGIN.example.test/jwks/"),
        ("keys_address", "https://login.example.test/a/%2e%2e/jwks/"),
        ("keys_address", "https://login.example.test/a/%2E/jwks/"),
        ("keys_address", "https://login.example.test/jw\tks/"),
        ("keys_address", "https://login.example.test/jw\rks/"),
        ("keys_address", "https://login.example.test/jw\nks/"),
        ("keys_address", "https://login.example.test/jwks/\x7f"),
        ("keys_address", "\x02https://login.example.test/jwks/"),
        ("keys_address", "https://login.example.test/jwks/?"),
        ("keys_address", "https://login.example.test/jwks/#"),
        ("keys_address", "https://login.example.test/jwks%0D%0A/"),
        ("keys_address", "https://login.example.test/jwks%1f/"),
        ("audience", ""),
        ("audience", "   "),
        ("audience", None),
        ("login", ""),
        ("login", " a-login"),
        ("login", ["a-login"]),
    ],
)
def test_a_bad_part_is_refused_by_name(outbound, part, value):
    with pytest.raises(CheckerRefusedError, match=part.replace("_", " ")) as refusal:
        LoginTokenChecker(
            **{**GOOD, part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


def test_a_bad_host_the_issuer_and_keys_address_share_is_refused_as_the_issuers(outbound):
    bad_host = "login_service.example.test"
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {"issuer": f"https://{bad_host}/a/", "keys_address": f"https://{bad_host}/k/"},
            person=ActorKind.PERSON_AT_THE_CLIENT,
            outbound=outbound,
        )
    assert refusal.value.part is Part.ISSUER


def test_a_refusal_is_still_a_value_error():
    assert issubclass(CheckerRefusedError, ValueError)


def test_a_checker_needs_the_outbound_guard():
    not_the_guard: Any = object()
    with pytest.raises(CheckerRefusedError, match="outbound guard") as refusal:
        LoginTokenChecker(**GOOD, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=not_the_guard)
    assert refusal.value.part is None


# Alobar ID (Authentik) names an issuer `https://<host>/application/o/<slug>/`. The host and slug
# here are made up.
MADE_UP_HOST = "id.made-up-host.example.test"
ALOBAR_ID_FORM = f"https://{MADE_UP_HOST}/application/o/made-up-slug/"


@pytest.mark.parametrize("issuer", [ALOBAR_ID_FORM, f"https://{MADE_UP_HOST}"])
def test_an_issuer_with_no_path_or_a_plain_one_is_accepted(outbound, issuer):
    keys_address = f"https://{MADE_UP_HOST}/application/o/made-up-slug/jwks/"
    LoginTokenChecker(
        **{**GOOD, "issuer": issuer, "keys_address": keys_address},
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=outbound,
    )


def test_an_answer_is_never_read_as_true_or_false(checker, login_service):
    answer = checker.check(login_service.token())
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": Checked.WHO_IT_IS},
        {"answer": Checked.WHO_IT_IS, "actor": Actor(ActorKind.MODULE, "a-module")},
        {"answer": Checked.REFUSED},
        {
            "answer": Checked.REFUSED,
            "refusal": Refusal.NOT_THE_LOGIN,
            "actor": Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login"),
        },
        {"answer": Checked.COULDNT_CHECK},
        {"answer": Checked.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_THE_LOGIN},
        {"answer": "who it is"},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields):
    with pytest.raises(ValueError):
        TokenAnswer(**fields)


@pytest.mark.parametrize("kind", [ActorKind.PERSON_AT_THE_CLIENT, ActorKind.WARDEN])
def test_who_it_is_names_a_person_at_the_client_or_the_warden(kind):
    """The Warden signs in with a login token too (D-128)."""
    actor = Actor(kind, "a-login")
    assert TokenAnswer(Checked.WHO_IT_IS, actor=actor).actor == actor


@pytest.mark.parametrize("kind", [ActorKind.MODEL, ActorKind.MODULE, ActorKind.INSTANCE])
def test_who_it_is_never_names_a_machine(kind):
    with pytest.raises(ValueError, match="a person"):
        TokenAnswer(Checked.WHO_IT_IS, actor=Actor(kind, "a-machine"))


def test_a_refusal_names_its_check():
    answer = TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_FOR_THIS_AUDIENCE)
    assert answer.reason == Refusal.NOT_FOR_THIS_AUDIENCE.value


def test_the_leeway_is_a_small_fixed_number_of_seconds():
    assert 0 <= LEEWAY_SECONDS <= 60


def test_a_token_expired_within_the_leeway_is_still_accepted(checker, login_service):
    claims = login_service.claims(exp=int(time.time()) - LEEWAY_SECONDS // 2)
    assert checker.check(login_service.token(claims)).answer is Checked.WHO_IT_IS


def test_a_token_expired_past_the_leeway_is_refused(checker, login_service):
    claims = login_service.claims(exp=int(time.time()) - LEEWAY_SECONDS - 5)
    assert checker.check(login_service.token(claims)).refusal is Refusal.OUT_OF_ITS_TIME


def test_a_request_the_guard_refuses_gives_couldnt_check(login_service, keys_sender):
    class RefusingOutbound(WatchedOutbound):
        def send(self, method, host, path, **kwargs):
            raise Refused("the permit refuses it")

    checker = LoginTokenChecker(
        **GOOD, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=RefusingOutbound(keys_sender)
    )
    assert checker.check(login_service.token()).answer is Checked.COULDNT_CHECK


# Tokens that fail two checks at once, or miss two required claims: which refusal each gets is
# pinned, so sharing the checks with the sign-in check doesn't change it.
@pytest.mark.parametrize(
    ("changed", "refusal"),
    [
        ({"aud": "another-audience", "sub": "another-login"}, Refusal.NOT_FOR_THIS_AUDIENCE),
        ({"exp": 1, "aud": "another-audience"}, Refusal.OUT_OF_ITS_TIME),
        (
            {"iss": "https://another.example.test/", "sub": "another-login"},
            Refusal.NOT_SIGNED_BY_THE_SERVICE,
        ),
        ({"exp": 1, "sub": "another-login"}, Refusal.OUT_OF_ITS_TIME),
        ({"aud": None, "sub": None}, Refusal.NOT_FOR_THIS_AUDIENCE),
        ({"iss": None, "exp": None}, Refusal.NOT_SIGNED_BY_THE_SERVICE),
        ({"sub": None, "exp": None}, Refusal.NOT_THE_LOGIN),
    ],
)
def test_a_token_that_fails_two_checks_gets_one_pinned_refusal(
    checker, login_service, changed, refusal
):
    answer = checker.check(login_service.token(login_service.claims(**changed)))
    assert answer.refusal is refusal


# A checker given two bad parts refuses the one it judges first; the order is pinned, so sharing
# the judging with the sign-in check doesn't change it.
@pytest.mark.parametrize(
    ("changed", "part"),
    [
        ({"login": "", "outbound": object()}, Part.LOGIN),
        ({"audience": "", "login": ""}, Part.AUDIENCE),
        ({"keys_address": "http://x/", "audience": ""}, Part.KEYS_ADDRESS),
        ({"outbound": object(), "person": ActorKind.MODULE}, None),
    ],
)
def test_a_checker_given_two_bad_parts_refuses_the_one_judged_first(outbound, changed, part):
    given: dict[str, Any] = {
        **GOOD,
        "person": ActorKind.PERSON_AT_THE_CLIENT,
        "outbound": outbound,
        **changed,
    }
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(**given)
    assert refusal.value.part is part
    if part is None:
        assert "outbound guard" in str(refusal.value)
