"""The six login settings, declared together, and the check that the Warden's differ from the
client's."""

import pytest

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    EVERY_LOGIN_SETTING,
    LOGIN,
    LOGIN_SERVICE,
    LOGIN_SETTINGS,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_VIEW,
    check_the_logins_differ,
)
from sds.instance.declarations import Declarations
from sds.instance.settings import Settings, SettingsRefusedError
from tests.identity_and_secrets.conftest import AUDIENCE
from tests.identity_and_secrets.conftest import LOGIN as THE_CLIENTS_LOGIN
from tests.identity_and_secrets.distinct_logins.conftest import EVERY_SETTING_LINE

SAME_VIEWS = "wardens_view: it's the same as change_manager"
SAME_LOGINS = "wardens_login: it's the same as login"


def test_the_six_are_the_clients_four_and_the_wardens_two():
    assert EVERY_LOGIN_SETTING == (*LOGIN_SETTINGS, WARDENS_VIEW, WARDENS_LOGIN)


def test_declarations_take_the_six_each_once():
    declarations = Declarations(EVERY_LOGIN_SETTING)
    assert len(declarations.settings) == len(declarations.names) == 6
    assert declarations.names == frozenset(EVERY_SETTING_LINE)


def test_distinct_logins_pass(read_every_login_setting):
    assert check_the_logins_differ(read_every_login_setting()) is None


def test_equal_views_refuse_naming_both(read_every_login_setting):
    settings = read_every_login_setting(wardens_view=AUDIENCE)
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_logins_differ(settings)
    assert refusal.value.problems == (SAME_VIEWS,)


def test_equal_logins_refuse_naming_both(read_every_login_setting):
    settings = read_every_login_setting(wardens_login=THE_CLIENTS_LOGIN)
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_logins_differ(settings)
    assert refusal.value.problems == (SAME_LOGINS,)


def test_both_equal_give_both_problems_in_one_refusal(read_every_login_setting):
    settings = read_every_login_setting(wardens_view=AUDIENCE, wardens_login=THE_CLIENTS_LOGIN)
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_logins_differ(settings)
    assert refusal.value.problems == (SAME_VIEWS, SAME_LOGINS)


@pytest.mark.parametrize(
    "changes",
    [
        {"wardens_view": AUDIENCE.upper()},
        {"wardens_login": THE_CLIENTS_LOGIN.upper()},
        {"wardens_view": AUDIENCE.upper(), "wardens_login": THE_CLIENTS_LOGIN.upper()},
    ],
)
def test_values_that_differ_only_by_case_pass(read_every_login_setting, changes):
    # The checkers give the audience and the login to PyJWT, which compares `aud` and `sub` exactly
    # (`login_tokens._SharedChecks._verified`), so a token for one isn't a token for the other.
    assert check_the_logins_differ(read_every_login_setting(**changes)) is None


@pytest.mark.parametrize("setting", [WARDENS_VIEW, WARDENS_LOGIN])
def test_values_that_differ_only_by_a_trailing_space_pass(setting):
    # A trailing space is refused when a file is read, so these settings are made directly: the
    # check compares exactly, as the checkers do, and trims nothing itself.
    values = {
        LOGIN_SERVICE: "unused",
        PUBLISHED_KEYS: "unused",
        CHANGE_MANAGER: AUDIENCE,
        LOGIN: THE_CLIENTS_LOGIN,
        WARDENS_VIEW: AUDIENCE,
        WARDENS_LOGIN: THE_CLIENTS_LOGIN,
    }
    values[setting] += " "
    other = WARDENS_LOGIN if setting is WARDENS_VIEW else WARDENS_VIEW
    values[other] = f"another-{other.name}"
    assert check_the_logins_differ(Settings(tuple(values.items()))) is None


@pytest.mark.parametrize("missing", EVERY_LOGIN_SETTING)
def test_a_missing_setting_raises(read_every_login_setting, missing):
    read = read_every_login_setting()
    settings = Settings(tuple((s, read.value_of(s)) for s in read.declared if s != missing))
    with pytest.raises(LookupError) as raised:
        check_the_logins_differ(settings)
    assert missing.name in str(raised.value)
