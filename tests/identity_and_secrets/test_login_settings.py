"""The login token check's four settings, and the checker built from them once they're read."""

from typing import Any

import pytest

from sds.identity_and_secrets import login_settings
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    LOGIN_SETTINGS,
    PUBLISHED_KEYS,
    login_token_checker,
)
from sds.identity_and_secrets.login_tokens import Checked, CheckerRefusedError, Part, Refusal
from sds.instance.declarations import Declarations
from sds.instance.kinds import BoundedName, HttpsAddress
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import LOGIN as THE_LOGIN
from tests.identity_and_secrets.conftest import LOGIN_HOST, LOGIN_SETTING_LINES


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


@pytest.mark.parametrize(
    ("setting", "value", "refusal"),
    [
        (
            LOGIN_SERVICE,
            f"https://{LOGIN_HOST}/application/o/another-change-manager/",
            Refusal.NOT_SIGNED_BY_THE_SERVICE,
        ),
        (CHANGE_MANAGER, "another-change-manager", Refusal.NOT_FOR_THIS_CHANGE_MANAGER),
        (LOGIN, "another-login-at-the-client", Refusal.NOT_THE_LOGIN),
    ],
)
def test_the_checker_takes_each_value_from_its_setting(
    read_login_settings, outbound, login_service, setting, value, refusal
):
    checker = login_token_checker(read_login_settings(**{setting.name: value}), outbound)
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is refusal


def test_the_checker_fetches_the_keys_from_their_setting(
    read_login_settings, outbound, login_service, keys_sender
):
    keys_address = f"https://{LOGIN_HOST}/another/path/to/the/keys/"
    checker = login_token_checker(
        read_login_settings(**{PUBLISHED_KEYS.name: keys_address}), outbound
    )
    checker.check(login_service.token())
    assert [url for _method, url, _headers, _body in keys_sender.sent] == [keys_address]


# Wording no check reads: the builder names the setting from the refusal's part alone.
MADE_UP_WORDING = "made-up wording that names no part"


@pytest.mark.parametrize(
    ("part", "setting"),
    [
        (Part.ISSUER, LOGIN_SERVICE),
        (Part.KEYS_ADDRESS, PUBLISHED_KEYS),
        (Part.AUDIENCE, CHANGE_MANAGER),
        (Part.LOGIN, LOGIN),
    ],
)
def test_a_refusal_names_the_setting_of_its_part_whatever_its_wording(
    read_login_settings, outbound, monkeypatch, part, setting
):
    def refuse(**_parts: object) -> None:
        raise CheckerRefusedError(MADE_UP_WORDING, part)

    monkeypatch.setattr(login_settings, "LoginTokenChecker", refuse)
    with pytest.raises(SettingsRefusedError) as refusal:
        login_token_checker(read_login_settings(), outbound)
    assert refusal.value.problems == (f"{setting.name}: {MADE_UP_WORDING}",)


def test_every_part_has_its_setting():
    assert set(login_settings.SETTING_OF) == set(Part)
    assert set(login_settings.SETTING_OF.values()) == set(LOGIN_SETTINGS)


def test_settings_that_dont_hold_the_login_settings_are_not_used(outbound):
    with pytest.raises(LookupError, match=LOGIN_SERVICE.name):
        login_token_checker(Settings(()), outbound)


def test_a_refusal_that_isnt_a_settings_is_raised_as_it_is(read_login_settings):
    not_the_guard: Any = object()
    with pytest.raises(CheckerRefusedError, match="outbound guard") as refusal:
        login_token_checker(read_login_settings(), not_the_guard)
    assert refusal.value.part is None
