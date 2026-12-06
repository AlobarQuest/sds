"""The sign-in's parts, built from Change Manager's settings (rule 20): the sign-in token check, and
the login service's two sign-in addresses, each on its host with a plain path. A bad one refuses at
start, naming its setting and never its value."""

import secrets
from typing import Any

import pytest

from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_TOKEN,
    read_change_managers_settings,
)
from sds.change_manager.sign_in_parts import (
    A_FIXED_PATH,
    AN_ESCAPE,
    FIXED_PATHS,
    NOT_A_PLAIN_PATH,
    sign_in_parts,
)
from sds.identity_and_secrets.login_settings import LOGIN_SERVICE, PUBLISHED_KEYS
from sds.identity_and_secrets.login_tokens import CheckerRefusedError, SignInTokenChecker
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.settings import SettingsRefusedError
from tests.change_manager.conftest import (
    AUTHORIZATION_ADDRESS,
    CALLBACK_PATH,
    CHANGE_MANAGER_ADDRESS_VALUE,
    CHANGE_MANAGER_BASE,
    TOKEN_PATH,
)
from tests.identity_and_secrets.conftest import AUDIENCE, LOGIN_HOST

ADDRESSES = (LOGIN_SERVICE_AUTHORIZATION, LOGIN_SERVICE_TOKEN)


@pytest.fixture
def marker():
    return f"marker{secrets.token_hex(8)}"


@pytest.fixture
def outbound():
    def never(method, url, headers, body, timeout):
        raise AssertionError("building the parts sends nothing")

    return Outbound(never, sleep=lambda _seconds: None)


def built(settings_file, outbound, **changes):
    quoted = {name: f'"{value}"' for name, value in changes.items()}
    return sign_in_parts(read_change_managers_settings(settings_file(**quoted)), outbound)


def refusal_of(settings_file, outbound, **changes):
    with pytest.raises(SettingsRefusedError) as refusal:
        built(settings_file, outbound, **changes)
    return refusal.value


def test_the_good_settings_give_the_parts(settings_file, outbound):
    parts = built(settings_file, outbound)
    assert type(parts.checker) is SignInTokenChecker
    assert parts.outbound is outbound
    assert parts.authorization_address == AUTHORIZATION_ADDRESS
    assert (parts.token_host, parts.token_path) == (LOGIN_HOST, TOKEN_PATH)
    assert parts.change_manager == AUDIENCE
    assert parts.change_manager_address == CHANGE_MANAGER_ADDRESS_VALUE


@pytest.mark.parametrize("setting", ADDRESSES, ids=lambda setting: setting.name)
@pytest.mark.parametrize(
    "bad",
    [
        "https://{marker}.example.test/application/o/sign-in/",
        "https://{marker}." + LOGIN_HOST + "/application/o/sign-in/",
        "https://" + LOGIN_HOST + ".{marker}.test/application/o/sign-in/",
    ],
)
def test_an_address_off_the_login_services_host_refuses_naming_its_setting(
    settings_file, outbound, marker, setting, bad
):
    refused = refusal_of(settings_file, outbound, **{setting.name: bad.format(marker=marker)})
    (said,) = refused.problems
    assert said == f"{setting.name}: it isn't on the login service's host"
    assert marker not in str(refused)


@pytest.mark.parametrize("setting", ADDRESSES, ids=lambda setting: setting.name)
@pytest.mark.parametrize(
    "path",
    [
        "",
        "/{marker}/../token/",
        "/{marker}/./token/",
        "/{marker}/..",
        "/{marker}/%2e%2e/token/",
        "/{marker}/%2E./token/",
        "/{marker}|/token/",
        "/{marker}%zz/token/",
        "/{marker}\\\\/token/",
    ],
)
def test_an_address_without_a_plain_path_refuses_naming_its_setting(
    settings_file, outbound, marker, setting, path
):
    address = f"https://{LOGIN_HOST}{path.format(marker=marker)}"
    refused = refusal_of(settings_file, outbound, **{setting.name: address})
    (said,) = refused.problems
    assert said == (
        f"{setting.name}: it has no path, or one with a dot segment or a character a path"
        " can't hold"
    )
    assert marker not in str(refused)


def test_a_bad_login_service_is_named_before_an_address_on_its_host(settings_file, outbound):
    # Every address shares the bad host, and the refusal names the login service alone.
    host = "LOGIN.example.test"
    refused = refusal_of(
        settings_file,
        outbound,
        **{
            LOGIN_SERVICE.name: f"https://{host}/application/o/made-up/",
            PUBLISHED_KEYS.name: f"https://{host}/application/o/made-up/jwks/",
            LOGIN_SERVICE_AUTHORIZATION.name: f"https://{host}/application/o/authorize/",
            LOGIN_SERVICE_TOKEN.name: f"https://{host}/application/o/token/",
        },
    )
    (said,) = refused.problems
    assert said.startswith(f"{LOGIN_SERVICE.name}: ")


def test_published_keys_off_the_host_refuse_naming_their_setting(settings_file, outbound, marker):
    refused = refusal_of(
        settings_file, outbound, **{PUBLISHED_KEYS.name: f"https://{marker}.example.test/jwks/"}
    )
    (said,) = refused.problems
    assert said.startswith(f"{PUBLISHED_KEYS.name}: ")
    assert marker not in str(refused)


def test_a_refusal_about_no_setting_is_raised_as_it_is(settings_file):
    settings = read_change_managers_settings(settings_file())
    not_the_guard: Any = object()
    with pytest.raises(CheckerRefusedError) as refusal:
        sign_in_parts(settings, not_the_guard)
    assert refusal.value.part is None


# The callback's path: Change Manager's own address's, judged at start, as a route can be mounted.


def test_the_callback_path_is_change_managers_addresss_path(settings_file, outbound):
    parts = built(settings_file, outbound)
    assert parts.callback_path == CALLBACK_PATH


@pytest.mark.parametrize(
    "path",
    [
        "/{marker}/../signed-in/",
        "/{marker}/./signed-in/",
        "/{marker}/%2e%2e/signed-in/",
        "/{marker}|/signed-in/",
    ],
)
def test_a_callback_path_that_isnt_plain_refuses_naming_its_setting(
    settings_file, outbound, marker, path
):
    address = f"{CHANGE_MANAGER_BASE}{path.format(marker=marker)}"
    refused = refusal_of(settings_file, outbound, **{CHANGE_MANAGER_ADDRESS.name: address})
    assert refused.problems == (f"{CHANGE_MANAGER_ADDRESS.name}: {NOT_A_PLAIN_PATH}",)
    assert marker not in str(refused)


@pytest.mark.parametrize("path", ["/", *sorted(FIXED_PATHS)])
def test_a_callback_path_change_manager_already_routes_refuses_naming_its_setting(
    settings_file, outbound, path
):
    refused = refusal_of(
        settings_file, outbound, **{CHANGE_MANAGER_ADDRESS.name: f"{CHANGE_MANAGER_BASE}{path}"}
    )
    assert refused.problems == (f"{CHANGE_MANAGER_ADDRESS.name}: {A_FIXED_PATH}",)


@pytest.mark.parametrize("path", ["/{marker}%2Dsigned-in/", "/sign%2Din", "/{marker}/%41/"])
def test_a_callback_path_with_an_escape_refuses_naming_its_setting(
    settings_file, outbound, marker, path
):
    # A route is matched on the path with its escapes undone, so one mounted at an escape never
    # answers.
    address = f"{CHANGE_MANAGER_BASE}{path.format(marker=marker)}"
    refused = refusal_of(settings_file, outbound, **{CHANGE_MANAGER_ADDRESS.name: address})
    assert refused.problems == (f"{CHANGE_MANAGER_ADDRESS.name}: {AN_ESCAPE}",)
    assert marker not in str(refused)
