"""Rule 20, the Warden's login settings' part: a bad one stops the instance, and is named.

A refusal names the Warden's setting, never the client's `change_manager` or `login`.
"""

import pytest

from sds.identity_and_secrets.login_settings import (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_VIEW,
    wardens_login_token_checker,
)
from sds.instance.settings import Settings, SettingsRefusedError
from tests.identity_and_secrets.conftest import ISSUER, KEYS_ADDRESS
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE

GOOD = {
    LOGIN_SERVICE: ISSUER,
    PUBLISHED_KEYS: KEYS_ADDRESS,
    WARDENS_VIEW: WARDENS_AUDIENCE,
    WARDENS_LOGIN: THE_WARDENS_LOGIN,
}


@pytest.mark.parametrize("setting", [WARDENS_VIEW, WARDENS_LOGIN])
def test_rule_20_a_missing_wardens_setting_is_named(read_wardens_settings, setting):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_wardens_settings(**{setting.name: None})
    (said,) = refusal.value.problems
    assert said.startswith(f"{setting.name}: ")


@pytest.mark.parametrize("setting", [WARDENS_VIEW, WARDENS_LOGIN])
@pytest.mark.parametrize("value", ["a name with spaces", "x" * 300, ""])
def test_rule_20_a_malformed_wardens_setting_is_named(read_wardens_settings, setting, value):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_wardens_settings(**{setting.name: value})
    (said,) = refusal.value.problems
    assert said.startswith(f"{setting.name}: ")


@pytest.mark.parametrize("setting", [WARDENS_VIEW, WARDENS_LOGIN])
@pytest.mark.parametrize("value", ["", " a", "a ", None])
def test_rule_20_a_value_the_checker_refuses_names_the_wardens_setting(outbound, setting, value):
    settings = Settings(tuple((GOOD | {setting: value}).items()))
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(settings, outbound)
    (said,) = refusal.value.problems
    assert said.startswith(f"{setting.name}: the ")
