"""Rule 32, this area's part: a login setting the checker can't read as written refuses.

An address that would be read as another one, because reading it drops a character or a server
resolves its path to another path, never builds a checker: it's refused by the part's name.
"""

from urllib.parse import unquote, urlsplit

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.login_tokens import CheckerRefusedError, LoginTokenChecker, Part
from sds.identity_and_secrets.outbound import without_dot_segments
from sds.identity_and_secrets.secret_ids import check_secret_ids
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS, LOGIN

GOOD = {"issuer": ISSUER, "keys_address": KEYS_ADDRESS, "audience": AUDIENCE, "login": LOGIN}


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", "https://login.example.test/application/o/made-up\tchange-manager/"),
        ("keys_address", "https://login.example.test/application/o/made-up\r\nchange-manager/"),
        ("issuer", "\x01https://login.example.test/application/o/made-up-change-manager/"),
        ("keys_address", "\x02https://login.example.test/application/o/made-up-change-manager/"),
    ],
)
def test_rule_32_an_address_read_without_a_character_it_holds_refuses(outbound, part, value):
    assert urlsplit(value).geturl() != value
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize(
    "issuer",
    [
        "https://login.example.test/application/o/a/../made-up-change-manager/",
        "https://login.example.test/application/o/./made-up-change-manager/",
    ],
)
def test_rule_32_an_issuer_whose_path_resolves_to_another_refuses(outbound, issuer):
    path = urlsplit(issuer).path
    assert without_dot_segments(path) != path
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {"issuer": issuer}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part.ISSUER


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", "https://login.example.test/application/o/made-up%0Achange-manager/"),
        ("keys_address", "https://login.example.test/application/o/made-up%00/jwks/"),
    ],
)
def test_rule_32_an_address_holding_an_escaped_control_character_refuses(outbound, part, value):
    assert "\n" in unquote(value) or "\x00" in unquote(value)
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize(
    ("part", "value"),
    [
        ("issuer", "https://login.example.test/application/o/made-up-change-manager/?"),
        ("issuer", "https://login.example.test/application/o/made-up-change-manager/#"),
        ("keys_address", "https://login.example.test/application/o/made-up/jwks/?"),
        ("keys_address", "https://login.example.test/application/o/made-up/jwks/#"),
    ],
)
def test_rule_32_an_address_with_an_empty_query_or_fragment_refuses(outbound, part, value):
    assert urlsplit(value).geturl() != value
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))


@pytest.mark.parametrize("scheme", ["HTTPS://", "Https://", "hTTps://"])
@pytest.mark.parametrize("part", ["issuer", "keys_address"])
def test_rule_32_an_address_whose_scheme_isnt_written_in_lowercase_refuses(outbound, scheme, part):
    value = GOOD[part].replace("https://", scheme, 1)
    assert urlsplit(value).scheme == "https"
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    assert refusal.value.part is Part(part.replace("_", " "))
    assert "lowercase https://" in str(refusal.value)


@pytest.mark.parametrize("part", ["issuer", "keys_address"])
def test_rule_32_an_address_with_an_empty_port_refuses_by_the_port(outbound, part):
    host = urlsplit(GOOD[part]).hostname
    value = GOOD[part].replace(f"{host}/", f"{host}:/", 1)
    assert urlsplit(value).port is None
    with pytest.raises(CheckerRefusedError) as refusal:
        LoginTokenChecker(
            **GOOD | {part: value}, person=ActorKind.PERSON_AT_THE_CLIENT, outbound=outbound
        )
    named = Part(part.replace("_", " "))
    assert refusal.value.part is named
    assert str(refusal.value) == f"the {named.value} is an https:// address, with no user or port"


@pytest.mark.parametrize("given", [None, ["record_password"], {1: "an ID"}, {"a_name": 1}])
def test_rule_32_a_map_of_secret_ids_that_cant_be_read_is_never_passed(given):
    checked = check_secret_ids(given)
    assert checked.answer is Answer.COULDNT_CHECK
    assert checked.reason.startswith("the settings' map of secret IDs couldn't be read")
