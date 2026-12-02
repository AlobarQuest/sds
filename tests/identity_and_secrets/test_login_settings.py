"""The login token check's four settings, and the checker built from them once they're read."""

from typing import Any

import pytest

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    LOGIN_SETTINGS,
    PUBLISHED_KEYS,
    login_token_checker,
)
from sds.identity_and_secrets.login_tokens import Checked
from sds.instance.declarations import Declarations
from sds.instance.kinds import BoundedName, HttpsAddress
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import LOGIN as THE_LOGIN
from tests.identity_and_secrets.conftest import LOGIN_SETTING_LINES


def test_there_is_one_setting_for_each_value_the_checker_takes():
    assert LOGIN_SETTINGS == (LOGIN_SERVICE, PUBLISHED_KEYS, CHANGE_MANAGER, LOGIN)
    assert [type(setting) for setting in LOGIN_SETTINGS] == [
        HttpsAddress,
        HttpsAddress,
        BoundedName,
        BoundedName,
    ]
    assert Declarations(LOGIN_SETTINGS).names == frozenset(LOGIN_SETTING_LINES)


def test_a_checker_built_from_read_settings_checks_a_token(
    read_login_settings, outbound, login_service
):
    checker = login_token_checker(read_login_settings(), outbound)
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.WHO_IT_IS
    assert answer.actor == Actor(ActorKind.PERSON_AT_THE_CLIENT, THE_LOGIN)


def test_the_checker_takes_each_value_from_its_setting(
    read_login_settings, outbound, login_service
):
    checker = login_token_checker(
        read_login_settings(**{CHANGE_MANAGER.name: "another-change-manager"}), outbound
    )
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.REFUSED


def test_settings_that_dont_hold_the_login_settings_are_not_used(outbound):
    with pytest.raises(LookupError, match=LOGIN_SERVICE.name):
        login_token_checker(Settings(()), outbound)


def test_a_refusal_that_isnt_a_settings_is_raised_as_it_is(read_login_settings):
    not_the_guard: Any = object()
    with pytest.raises(ValueError, match="outbound guard") as refusal:
        login_token_checker(read_login_settings(), not_the_guard)
    assert not isinstance(refusal.value, SettingsRefusedError)
