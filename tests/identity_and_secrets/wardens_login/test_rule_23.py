"""Rule 23, the Warden's login settings' part: no refusal repeats a setting's value or a token."""

import pytest

from sds.identity_and_secrets.login_settings import (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_VIEW,
    wardens_login_token_checker,
)
from sds.identity_and_secrets.login_tokens import Checked
from sds.instance.settings import Settings, SettingsRefusedError
from tests.identity_and_secrets.conftest import ISSUER, KEYS_ADDRESS
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE

HIDDEN = "hidden-9f3a"


def _said(refusal: SettingsRefusedError) -> str:
    cause = refusal.__cause__
    assert cause is not None
    return f"{refusal} {refusal.problems} {cause} {cause.args} {vars(cause)}"


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (WARDENS_VIEW, f" {HIDDEN}"),
        (WARDENS_LOGIN, f"{HIDDEN} "),
    ],
)
def test_rule_23_a_bad_wardens_setting_is_named_without_its_value(outbound, setting, value):
    good = {
        LOGIN_SERVICE: ISSUER,
        PUBLISHED_KEYS: KEYS_ADDRESS,
        WARDENS_VIEW: WARDENS_AUDIENCE,
        WARDENS_LOGIN: THE_WARDENS_LOGIN,
    }
    settings = Settings(tuple((good | {setting: value}).items()))
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    said = _said(refusal.value)
    assert said.startswith(f"{setting.name}: ")
    assert HIDDEN not in said


@pytest.mark.parametrize(
    "keys_address",
    [
        f"https://{HIDDEN}.example.test/jwks/",
        f"https://login.example.test/{HIDDEN}/../jwks/",
        f"https://login.example.test/{HIDDEN}/%2e%2e/jwks/",
    ],
)
def test_rule_23_a_shared_setting_the_wardens_checker_refuses_is_named_without_its_value(
    read_wardens_settings, outbound, keys_address
):
    settings = read_wardens_settings(login_service_published_keys=keys_address)
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    said = _said(refusal.value)
    assert said.startswith("login_service_published_keys: ")
    assert HIDDEN not in said


def test_rule_23_an_issuer_the_wardens_checker_refuses_is_named_without_its_value(
    read_wardens_settings, outbound
):
    # A TOML basic string in the configuration file, where a backslash is written doubled.
    settings = read_wardens_settings(login_service=f"https://login.example.test/{HIDDEN}\\\\b/")
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    said = _said(refusal.value)
    assert said.startswith("login_service: ")
    assert HIDDEN not in said


def test_rule_23_the_wardens_checker_never_repeats_a_token_or_its_claims(
    wardens_checker, login_service
):
    claims = login_service.claims(aud=WARDENS_AUDIENCE, sub=HIDDEN)
    token = login_service.token(claims)
    answer = wardens_checker.check(token)
    assert answer.answer is Checked.REFUSED
    shown = f"{answer} {answer.reason} {answer.refusal}"
    assert token.reveal() not in shown
    assert HIDDEN not in shown


@pytest.mark.parametrize(
    "issuer",
    [
        f"https://login.example.test/{HIDDEN}/../b/",
        f"https://login.example.test/{HIDDEN}/%2e%2e/b/",
    ],
)
def test_rule_23_an_issuer_with_a_dot_segment_is_named_by_the_wardens_builder_without_its_value(
    read_wardens_settings, outbound, issuer
):
    settings = read_wardens_settings(login_service=issuer)
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    said = _said(refusal.value)
    assert said.startswith("login_service: ")
    assert HIDDEN not in said


def test_rule_23_a_bad_host_both_addresses_share_is_named_by_the_wardens_builder_without_its_value(
    read_wardens_settings, outbound
):
    bad_host = f"{HIDDEN}_x.example.test"
    settings = read_wardens_settings(
        login_service=f"https://{bad_host}/a/",
        login_service_published_keys=f"https://{bad_host}/jwks/",
    )
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    said = _said(refusal.value)
    assert said.startswith("login_service: ")
    assert HIDDEN not in said
