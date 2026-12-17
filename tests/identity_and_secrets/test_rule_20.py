"""Rule 20, this area's part: a login setting the checker refuses stops the instance, and is named.

The kinds refuse most bad values when the settings are read. What only the checker can tell, such
as published keys on another host, is refused when the checker is built from the read settings,
and the refusal names the setting. A value the kinds already refuse is given straight to the
builder, in settings made here, to show that every refusal of the checker names its setting.
"""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import INVENTORY, Reached
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    login_token_checker,
)
from sds.identity_and_secrets.secret_ids import check_secret_ids
from sds.instance.settings import Settings, SettingsRefusedError
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS
from tests.identity_and_secrets.conftest import LOGIN as THE_LOGIN

KEYS = PUBLISHED_KEYS.name


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        ("https://another.example.test/jwks/", "the keys address is on the issuer's host"),
        ("https://LOGIN.example.test/jwks/", "the keys address is on the issuer's host"),
        ("https://login.example.test", "the keys address has a path"),
        ("https://login.example.test/a/../jwks/", "the keys address has a path"),
        ("https://login.example.test/a/%2e%2e/jwks/", "the keys address has a path"),
    ],
)
def test_rule_20_published_keys_the_checker_refuses_are_named(
    read_login_settings, outbound, value, problem
):
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(read_login_settings(**{KEYS: value}), outbound)
    (said,) = refusal.value.problems
    assert said.startswith(f"{KEYS}: {problem}")


def test_rule_20_an_issuer_with_a_backslash_in_its_path_is_named(read_login_settings, outbound):
    # The configuration file holds a TOML basic string, where a backslash is written doubled.
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(
            read_login_settings(**{LOGIN_SERVICE.name: "https://login.example.test/a\\\\b/"}),
            outbound,
        )
    (said,) = refusal.value.problems
    assert said.startswith(f"{LOGIN_SERVICE.name}: the issuer ")


@pytest.mark.parametrize(
    "issuer",
    [
        "https://login.example.test/a/../b/",
        "https://login.example.test/a/%2e%2e/b/",
        "https://login.example.test/a/./b/",
    ],
)
def test_rule_20_an_issuer_with_a_dot_segment_in_its_path_is_named(
    read_login_settings, outbound, issuer
):
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(read_login_settings(**{LOGIN_SERVICE.name: issuer}), outbound)
    (said,) = refusal.value.problems
    assert said.startswith(f"{LOGIN_SERVICE.name}: the issuer ")


def test_rule_20_a_bad_host_both_addresses_share_is_named_as_the_login_service(
    read_login_settings, outbound
):
    bad_host = "login_service.example.test"
    settings = read_login_settings(
        **{LOGIN_SERVICE.name: f"https://{bad_host}/a/", KEYS: f"https://{bad_host}/jwks/"}
    )
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    (said,) = refusal.value.problems
    assert said.startswith(f"{LOGIN_SERVICE.name}: the issuer ")


GOOD = {
    LOGIN_SERVICE: ISSUER,
    PUBLISHED_KEYS: KEYS_ADDRESS,
    CHANGE_MANAGER: AUDIENCE,
    LOGIN: THE_LOGIN,
}


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (LOGIN_SERVICE, "http://login.example.test/application/o/made-up-change-manager/"),
        (LOGIN_SERVICE, "https://someone@login.example.test/a/"),
        (LOGIN_SERVICE, 42),
        (LOGIN_SERVICE, "https://LOGIN.example.test/application/o/made-up-change-manager/"),
        (LOGIN_SERVICE, "https://login.example.test/application/o/made-up\tchange-manager/"),
        (PUBLISHED_KEYS, "https://login.example.test/application/o/made-up\nchange-manager/jwks/"),
        (PUBLISHED_KEYS, "http://login.example.test/jwks/"),
        (PUBLISHED_KEYS, "https://login.example.test:8443/jwks/"),
        (CHANGE_MANAGER, ""),
        (CHANGE_MANAGER, " a"),
        (LOGIN, ""),
        (LOGIN, None),
    ],
)
def test_rule_20_every_refusal_of_the_checker_names_its_setting(outbound, setting, value):
    values = GOOD | {setting: value}
    settings = Settings(tuple(values.items()))
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(settings, outbound)
    (said,) = refusal.value.problems
    assert said.startswith(f"{setting.name}: the ")


def test_rule_20_a_secret_the_settings_give_no_id_for_is_named():
    needed = [secret.name for secret in INVENTORY if secret.reached is Reached.BY_NAME]
    given = {name: "00000000-0000-4000-8000-000000000001" for name in needed[1:]}
    checked = check_secret_ids(given)
    assert checked.answer is Answer.FAILED
    assert checked.reason == f"{needed[0]}: the settings give no Bitwarden ID for it"
