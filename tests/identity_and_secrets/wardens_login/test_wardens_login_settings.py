"""The Warden's login settings, and the Warden's checker built from them once they're read."""

from typing import Any

import pytest

from sds.identity_and_secrets import login_settings
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    LOGIN_SETTINGS,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_LOGIN_SETTINGS,
    WARDENS_SETTING_OF,
    WARDENS_VIEW,
    wardens_login_token_checker,
)
from sds.identity_and_secrets.login_tokens import Checked, CheckerRefusedError, Part, Refusal
from sds.instance.declarations import Declarations
from sds.instance.kinds import LONGEST_NAME, BoundedName, HttpsAddress
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import LOGIN as THE_CLIENTS_LOGIN
from tests.identity_and_secrets.wardens_login.conftest import (
    THE_WARDENS_LOGIN,
    WARDENS_SETTING_LINES,
)


def test_the_wardens_settings_share_the_login_service_and_its_keys():
    assert WARDENS_LOGIN_SETTINGS == (LOGIN_SERVICE, PUBLISHED_KEYS, WARDENS_VIEW, WARDENS_LOGIN)
    assert [type(setting) for setting in WARDENS_LOGIN_SETTINGS] == [
        HttpsAddress,
        HttpsAddress,
        BoundedName,
        BoundedName,
    ]
    assert (WARDENS_VIEW.name, WARDENS_LOGIN.name) == ("wardens_view", "wardens_login")
    assert WARDENS_VIEW.longest == WARDENS_LOGIN.longest == LONGEST_NAME
    assert Declarations(WARDENS_LOGIN_SETTINGS).names == frozenset(WARDENS_SETTING_LINES)


def test_the_clients_settings_are_still_the_four():
    assert LOGIN_SETTINGS == (LOGIN_SERVICE, PUBLISHED_KEYS, CHANGE_MANAGER, LOGIN)


def test_every_part_has_its_wardens_setting():
    assert WARDENS_SETTING_OF == {
        Part.ISSUER: LOGIN_SERVICE,
        Part.KEYS_ADDRESS: PUBLISHED_KEYS,
        Part.AUDIENCE: WARDENS_VIEW,
        Part.LOGIN: WARDENS_LOGIN,
    }


def test_the_wardens_checker_names_the_warden(wardens_checker, wardens_token):
    answer = wardens_checker.check(wardens_token)
    assert answer.answer is Checked.WHO_IT_IS
    assert answer.actor == Actor(ActorKind.WARDEN, THE_WARDENS_LOGIN)


def test_the_clients_checker_still_names_a_person_at_the_client(checker, login_service):
    answer = checker.check(login_service.token())
    assert answer.actor == Actor(ActorKind.PERSON_AT_THE_CLIENT, THE_CLIENTS_LOGIN)


@pytest.mark.parametrize(
    ("setting", "value", "refusal"),
    [
        (WARDENS_VIEW, "another-view", Refusal.NOT_FOR_THIS_AUDIENCE),
        (WARDENS_LOGIN, "another-login", Refusal.NOT_THE_LOGIN),
    ],
)
def test_the_wardens_checker_takes_each_value_from_its_setting(
    read_wardens_settings, outbound, wardens_token, setting, value, refusal
):
    checker = wardens_login_token_checker(read_wardens_settings(**{setting.name: value}), outbound)
    answer = checker.check(wardens_token)
    assert answer.answer is Checked.REFUSED
    assert answer.refusal is refusal


# Wording no check reads: the builder names the setting from the refusal's part alone.
MADE_UP_WORDING = "made-up wording that names no part"


@pytest.mark.parametrize("part", list(Part))
def test_a_refusal_names_the_wardens_setting_of_its_part_whatever_its_wording(
    read_wardens_settings, outbound, monkeypatch, part
):
    def refuse(**_parts: object) -> None:
        raise CheckerRefusedError(MADE_UP_WORDING, part)

    monkeypatch.setattr(login_settings, "LoginTokenChecker", refuse)
    with pytest.raises(SettingsRefusedError) as refusal:
        wardens_login_token_checker(read_wardens_settings(), outbound)
    assert refusal.value.problems == (f"{WARDENS_SETTING_OF[part].name}: {MADE_UP_WORDING}",)


def test_settings_that_dont_hold_the_wardens_settings_are_not_used(outbound):
    shared_only = Settings(((LOGIN_SERVICE, WARDENS_SETTING_LINES[LOGIN_SERVICE.name]),))
    with pytest.raises(LookupError, match=PUBLISHED_KEYS.name):
        wardens_login_token_checker(shared_only, outbound)


def test_a_wardens_refusal_that_isnt_a_settings_is_raised_as_it_is(read_wardens_settings):
    not_the_guard: Any = object()
    with pytest.raises(CheckerRefusedError, match="outbound guard") as refusal:
        wardens_login_token_checker(read_wardens_settings(), not_the_guard)
    assert refusal.value.part is None
