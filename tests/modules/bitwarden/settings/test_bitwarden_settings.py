"""The Bitwarden adapter's six settings, and the check that its two projects differ."""

import pytest

from sds.change_manager.settings import CHANGE_MANAGER_SETTINGS
from sds.identity_and_secrets.login_settings import EVERY_LOGIN_SETTING
from sds.instance.declarations import Declarations
from sds.instance.kinds import BitwardenId, HttpsAddress, WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.modules.bitwarden.settings import (
    API_SERVER,
    BITWARDEN_SETTINGS,
    CLIENT_PROJECT,
    IDENTITY_SERVER,
    ORGANIZATION,
    SDS_PROJECT,
    TIME_LIMIT,
    check_the_projects_differ,
)

SAME_PROJECTS = "bitwarden_client_project: it's the same as bitwarden_sds_project"


def test_the_six_settings_and_their_kinds():
    assert BITWARDEN_SETTINGS == (
        ORGANIZATION,
        SDS_PROJECT,
        CLIENT_PROJECT,
        API_SERVER,
        IDENTITY_SERVER,
        TIME_LIMIT,
    )
    assert [type(setting) for setting in BITWARDEN_SETTINGS] == [
        BitwardenId,
        BitwardenId,
        BitwardenId,
        HttpsAddress,
        HttpsAddress,
        WholeNumber,
    ]


def test_declarations_take_the_six_each_once(lines):
    declarations = Declarations(BITWARDEN_SETTINGS)
    assert len(declarations.settings) == len(declarations.names) == 6
    assert declarations.names == frozenset(lines)


def test_declarations_take_the_six_with_the_login_and_change_managers_settings():
    # The login settings and Change Manager's share three settings, declared once each.
    others = tuple(dict.fromkeys((*EVERY_LOGIN_SETTING, *CHANGE_MANAGER_SETTINGS)))
    declarations = Declarations((*BITWARDEN_SETTINGS, *others))
    assert len(declarations.names) == 6 + len(others)


def test_good_settings_are_read(read_bitwarden_settings, lines):
    settings = read_bitwarden_settings()
    assert {setting.name: settings.value_of(setting) for setting in BITWARDEN_SETTINGS} == lines
    assert check_the_projects_differ(settings) is None


def test_equal_projects_refuse_naming_both(read_bitwarden_settings, lines):
    settings = read_bitwarden_settings(bitwarden_client_project=lines["bitwarden_sds_project"])
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_projects_differ(settings)
    assert refusal.value.problems == (SAME_PROJECTS,)


def test_an_uppercase_project_refuses_as_a_bad_id_and_not_as_the_same(
    read_bitwarden_settings, lines
):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_bitwarden_settings(bitwarden_client_project=lines["bitwarden_sds_project"].upper())
    assert refusal.value.problems == (
        "bitwarden_client_project: it's outside what the code allows: a UUID in lowercase hex",
    )


def test_projects_that_differ_only_by_case_pass(read_bitwarden_settings):
    # Made directly, since a file refuses the uppercase one: the check compares exactly.
    read = read_bitwarden_settings()
    values = {setting: read.value_of(setting) for setting in BITWARDEN_SETTINGS}
    values[CLIENT_PROJECT] = values[SDS_PROJECT].upper()
    assert check_the_projects_differ(Settings(tuple(values.items()))) is None


@pytest.mark.parametrize("missing", [SDS_PROJECT, CLIENT_PROJECT])
def test_a_missing_project_setting_raises(read_bitwarden_settings, missing):
    read = read_bitwarden_settings()
    settings = Settings(tuple((s, read.value_of(s)) for s in read.declared if s != missing))
    with pytest.raises(LookupError) as raised:
        check_the_projects_differ(settings)
    assert missing.name in str(raised.value)
