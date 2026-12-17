"""Change Manager's settings: what it declares, and what it reads."""

import pytest

from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    CHANGE_MANAGER_SETTINGS,
    INSTANCE_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_TOKEN,
    read_change_managers_settings,
)
from sds.identity_and_secrets import login_settings
from sds.instance.kinds import HttpsAddress
from tests.change_manager.conftest import (
    AUTHORIZATION_ADDRESS,
    CHANGE_MANAGER_ADDRESS_VALUE,
    TOKEN_ADDRESS,
)
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS
from tests.identity_and_secrets.wardens_login.conftest import WARDENS_AUDIENCE


def test_it_declares_the_login_services_four_its_own_address_and_its_instances():
    assert len(CHANGE_MANAGER_SETTINGS) == 8
    (
        login_service,
        published_keys,
        change_manager,
        wardens_view,
        own,
        authorization,
        token,
        instance,
    ) = CHANGE_MANAGER_SETTINGS
    assert login_service is login_settings.LOGIN_SERVICE
    assert published_keys is login_settings.PUBLISHED_KEYS
    assert change_manager is login_settings.CHANGE_MANAGER
    assert wardens_view is login_settings.WARDENS_VIEW
    assert own is CHANGE_MANAGER_ADDRESS
    assert authorization is LOGIN_SERVICE_AUTHORIZATION
    assert token is LOGIN_SERVICE_TOKEN
    assert instance is INSTANCE_ADDRESS


def test_its_own_address_is_an_https_address_with_a_meaning():
    assert type(CHANGE_MANAGER_ADDRESS) is HttpsAddress
    assert CHANGE_MANAGER_ADDRESS.name == "change_manager_address"
    assert CHANGE_MANAGER_ADDRESS.meaning.strip()


def test_it_declares_no_login():
    for login in (login_settings.LOGIN, login_settings.WARDENS_LOGIN):
        assert login not in CHANGE_MANAGER_SETTINGS
        assert login.name not in {setting.name for setting in CHANGE_MANAGER_SETTINGS}


def test_it_reads_each_value_as_the_file_says_it(settings_file):
    settings = read_change_managers_settings(settings_file())
    assert settings.value_of(login_settings.LOGIN_SERVICE) == ISSUER
    assert settings.value_of(login_settings.PUBLISHED_KEYS) == KEYS_ADDRESS
    assert settings.value_of(login_settings.CHANGE_MANAGER) == AUDIENCE
    assert settings.value_of(login_settings.WARDENS_VIEW) == WARDENS_AUDIENCE
    assert settings.value_of(CHANGE_MANAGER_ADDRESS) == CHANGE_MANAGER_ADDRESS_VALUE
    assert settings.value_of(LOGIN_SERVICE_AUTHORIZATION) == AUTHORIZATION_ADDRESS
    assert settings.value_of(LOGIN_SERVICE_TOKEN) == TOKEN_ADDRESS


@pytest.mark.parametrize(
    ("setting", "name"),
    [
        (LOGIN_SERVICE_AUTHORIZATION, "login_service_authorization"),
        (LOGIN_SERVICE_TOKEN, "login_service_token"),
    ],
)
def test_the_login_services_two_addresses_are_https_addresses_with_a_meaning(setting, name):
    assert type(setting) is HttpsAddress
    assert setting.name == name
    assert setting.meaning.strip()
