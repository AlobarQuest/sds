"""Change Manager's settings: what it declares, and what it reads."""

from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    CHANGE_MANAGER_SETTINGS,
    read_change_managers_settings,
)
from sds.identity_and_secrets import login_settings
from sds.instance.kinds import HttpsAddress
from tests.change_manager.conftest import CHANGE_MANAGER_ADDRESS_VALUE
from tests.identity_and_secrets.conftest import AUDIENCE, ISSUER, KEYS_ADDRESS


def test_it_declares_the_login_services_three_and_its_own_address():
    assert len(CHANGE_MANAGER_SETTINGS) == 4
    login_service, published_keys, change_manager, own = CHANGE_MANAGER_SETTINGS
    assert login_service is login_settings.LOGIN_SERVICE
    assert published_keys is login_settings.PUBLISHED_KEYS
    assert change_manager is login_settings.CHANGE_MANAGER
    assert own is CHANGE_MANAGER_ADDRESS


def test_its_own_address_is_an_https_address_with_a_meaning():
    assert type(CHANGE_MANAGER_ADDRESS) is HttpsAddress
    assert CHANGE_MANAGER_ADDRESS.name == "change_manager_address"
    assert CHANGE_MANAGER_ADDRESS.meaning.strip()


def test_it_declares_no_login():
    assert login_settings.LOGIN not in CHANGE_MANAGER_SETTINGS
    assert "login" not in {setting.name for setting in CHANGE_MANAGER_SETTINGS}


def test_it_reads_each_value_as_the_file_says_it(settings_file):
    settings = read_change_managers_settings(settings_file())
    assert settings.value_of(login_settings.LOGIN_SERVICE) == ISSUER
    assert settings.value_of(login_settings.PUBLISHED_KEYS) == KEYS_ADDRESS
    assert settings.value_of(login_settings.CHANGE_MANAGER) == AUDIENCE
    assert settings.value_of(CHANGE_MANAGER_ADDRESS) == CHANGE_MANAGER_ADDRESS_VALUE
