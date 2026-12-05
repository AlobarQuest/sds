"""What an https address may hold: one test, which the setting kind and the login token checker
share. Each value here is made up."""

import pytest

from sds.identity_and_secrets.address_characters import (
    QUERY_OR_FRAGMENT,
    holds_only_address_characters,
    starts_with_https_scheme,
)
from sds.identity_and_secrets.login_tokens import CheckerRefusedError, LoginTokenChecker, Part
from sds.instance.kinds import HttpsAddress
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN

GOOD = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE, "login": LOGIN}
ADDRESS = HttpsAddress(name="service", meaning="Where the service is.")

# Alobar ID (Authentik) names an issuer `https://<host>/application/o/<slug>/`. The host and slug
# here are made up.
MADE_UP_HOST = "id.made-up-host.example.test"
ALOBAR_ID_FORM = f"https://{MADE_UP_HOST}/application/o/made-up-slug/"
ALOBAR_ID_KEYS = f"{ALOBAR_ID_FORM}jwks/"

# Each holds a character no address may hold, raw or escaped.
OUTSIDE = [
    "https://login.example.test/a b/",
    "https://login.example.test/a\tb/",
    "https://login.example.test/a\x7f/",
    "https://login.example.test/é/",
    "https://login.example.test/a%00/",
    "https://login.example.test/a%0a/",
    "https://login.example.test/a%0D%0A/",
    "https://login.example.test/a%1f/",
    "https://login.example.test/a%7F/",
    "",
]


@pytest.mark.parametrize("value", [ALOBAR_ID_FORM, ALOBAR_ID_KEYS, "https://a.example.test/a%20b/"])
def test_an_address_of_printable_ascii_holds_only_address_characters(value):
    assert holds_only_address_characters(value) is True


@pytest.mark.parametrize("value", OUTSIDE)
def test_an_address_with_a_character_outside_the_test_does_not(value):
    assert holds_only_address_characters(value) is False


def test_a_query_or_fragment_is_marked_by_a_question_mark_or_a_hash():
    assert frozenset({"?", "#"}) == QUERY_OR_FRAGMENT


def test_alobar_ids_issuer_form_is_accepted_by_the_kind_and_the_checker(outbound):
    assert ADDRESS.allows(ALOBAR_ID_FORM) is True
    assert ADDRESS.allows(ALOBAR_ID_KEYS) is True
    LoginTokenChecker(
        **GOOD | {"issuer": ALOBAR_ID_FORM, "keys_address": ALOBAR_ID_KEYS},
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=outbound,
    )


@pytest.mark.parametrize(
    "value",
    [
        *OUTSIDE,
        "https://login.example.test/a/?",
        "https://login.example.test/a/#",
        "https://login.example.test/a/?query=1",
    ],
)
@pytest.mark.parametrize("part", ["issuer", "keys_address"])
def test_the_kind_and_the_checker_both_refuse_an_address_outside_the_test(outbound, value, part):
    assert ADDRESS.allows(value) is False
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize(
    "value",
    [
        "HTTPS://login.example.test/a/",
        "Https://login.example.test/a/",
        "https://login.example.test:/a/",
        "https://login.example.test:8443/a/",
    ],
)
@pytest.mark.parametrize("part", ["issuer", "keys_address"])
def test_the_kind_and_the_checker_both_refuse_another_scheme_or_a_port(outbound, value, part):
    assert ADDRESS.allows(value) is False
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize(
    ("value", "expected"),
    [(ALOBAR_ID_FORM, True), ("HTTPS://a.example.test/", False), ("http://a.example.test/", False)],
)
def test_an_https_address_starts_with_a_lowercase_https_scheme(value, expected):
    assert starts_with_https_scheme(value) is expected
