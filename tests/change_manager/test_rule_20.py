"""Rule 20, Change Manager's part: it refuses to start on a bad setting, and names the setting.

Each declared setting is tried missing, as the wrong kind, and outside what the code allows, and a
setting nothing declares is tried too. A refusal never holds the value: each bad value holds a
marker made when the test runs, and no refusal holds the marker.
"""

import json
import secrets

import pytest

from sds.change_manager.run import main
from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    INSTANCE_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_END_SESSION,
    LOGIN_SERVICE_TOKEN,
    read_change_managers_settings,
)
from sds.change_manager.sign_in_parts import sign_in_parts
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_VIEW,
)
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.settings import SettingsRefusedError
from tests.identity_and_secrets.conftest import AUDIENCE

DECLARED = (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    CHANGE_MANAGER,
    WARDENS_VIEW,
    CHANGE_MANAGER_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_TOKEN,
    INSTANCE_ADDRESS,
)


@pytest.fixture
def marker():
    return f"marker{secrets.token_hex(8)}"


def refusal_of(path):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_change_managers_settings(path)
    return refusal.value


def test_rule_20_the_good_settings_are_read(settings_file):
    settings = read_change_managers_settings(settings_file())
    assert set(settings.declared) == {*DECLARED, LOGIN_SERVICE_END_SESSION}


@pytest.mark.parametrize("setting", DECLARED, ids=lambda setting: setting.name)
def test_rule_20_a_missing_setting_refuses_and_is_named(settings_file, setting):
    refused = refusal_of(settings_file(left_out=(setting.name,)))
    assert refused.problems == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize("setting", DECLARED, ids=lambda setting: setting.name)
def test_rule_20_a_setting_of_the_wrong_kind_refuses_and_is_named(settings_file, setting, marker):
    refused = refusal_of(settings_file(**{setting.name: f'["{marker}"]'}))
    (said,) = refused.problems
    assert said.startswith(f"{setting.name}: it isn't ")
    assert marker not in str(refused)


@pytest.mark.parametrize(
    ("setting", "bad"),
    [
        (LOGIN_SERVICE, "http://{marker}.example.test/application/o/made-up/"),
        (PUBLISHED_KEYS, "https://{marker}.example.test:8443/jwks/"),
        (CHANGE_MANAGER, "{marker} with spaces"),
        (CHANGE_MANAGER, "{marker}" + "a" * 255),
        (WARDENS_VIEW, "{marker} with spaces"),
        (CHANGE_MANAGER_ADDRESS, "http://{marker}.example.test/signed-in/"),
        (CHANGE_MANAGER_ADDRESS, "https://{marker}.example.test/signed-in/?then=elsewhere"),
    ],
    ids=lambda value: getattr(value, "name", None),
)
def test_rule_20_a_setting_outside_what_the_code_allows_refuses_and_is_named(
    settings_file, setting, bad, marker
):
    refused = refusal_of(settings_file(**{setting.name: f'"{bad.format(marker=marker)}"'}))
    (said,) = refused.problems
    assert said == f"{setting.name}: it's outside what the code allows: {setting.limit}"
    assert marker not in str(refused)


@pytest.mark.parametrize("name", ["login", "client_secret", "made_up_setting"])
def test_rule_20_a_setting_nothing_declares_refuses_and_is_named(settings_file, name, marker):
    refused = refusal_of(settings_file(**{name: f'"{marker}"'}))
    assert refused.problems == (f"{name}: nothing declares it",)
    assert marker not in str(refused)


def test_rule_20_the_login_isnt_a_change_manager_setting(settings_file):
    # The instance checks the token's subject (rule 31); Change Manager holds no second copy.
    refused = refusal_of(settings_file(**{LOGIN.name: '"made-up-login-at-the-client"'}))
    assert refused.problems == (f"{LOGIN.name}: nothing declares it",)


def test_rule_20_every_bad_setting_is_named_at_once(settings_file, marker):
    path = settings_file(
        left_out=(LOGIN_SERVICE.name,),
        **{
            CHANGE_MANAGER.name: "42",
            CHANGE_MANAGER_ADDRESS.name: f'"http://{marker}.example.test/"',
        },
    )
    refused = refusal_of(path)
    named = {problem.partition(":")[0] for problem in refused.problems}
    assert named == {LOGIN_SERVICE.name, CHANGE_MANAGER.name, CHANGE_MANAGER_ADDRESS.name}
    assert marker not in str(refused)


# Change Manager's address is judged again when the sign-in's parts are built from the settings:
# its path is where the callback's route is mounted.


def parts_refusal_of(path):
    def never(method, url, headers, body, timeout, largest_body=None):
        raise AssertionError("building the parts sends nothing")

    with pytest.raises(SettingsRefusedError) as refusal:
        sign_in_parts(read_change_managers_settings(path), Outbound(never, sleep=lambda _s: None))
    return refusal.value


@pytest.mark.parametrize(
    "path",
    ["/", "/sign-in", "/health/live", "/version", "/{marker}/../signed-in/", "/{marker}%2Din/"],
)
def test_rule_20_a_change_manager_address_no_callback_can_be_mounted_at_refuses_and_is_named(
    settings_file, marker, path
):
    address = f"https://change-manager.example.test{path.format(marker=marker)}"
    refused = parts_refusal_of(settings_file(**{CHANGE_MANAGER_ADDRESS.name: f'"{address}"'}))
    (said,) = refused.problems
    assert said.startswith(f"{CHANGE_MANAGER_ADDRESS.name}: ")
    assert marker not in str(refused)
    assert address not in str(refused)


@pytest.mark.parametrize(
    "path", ["/works", "/works/{marker}", "/warden", "/warden/sign-in", "/warden/{marker}"]
)
def test_rule_20_a_change_manager_address_at_or_under_the_works_pages_refuses_and_is_named(
    settings_file, marker, path
):
    address = f"https://change-manager.example.test{path.format(marker=marker)}"
    refused = parts_refusal_of(settings_file(**{CHANGE_MANAGER_ADDRESS.name: f'"{address}"'}))
    (said,) = refused.problems
    assert said.startswith(f"{CHANGE_MANAGER_ADDRESS.name}: ")
    assert marker not in str(refused)
    assert address not in str(refused)


def test_rule_20_a_wardens_view_thats_the_clients_change_manager_refuses_and_is_named(
    settings_file, commit_file, capsys
):
    same = settings_file(**{WARDENS_VIEW.name: f'"{AUDIENCE}"'})
    code, served, [logged] = started(same, commit_file, capsys)
    assert (code, served) == (2, [])
    assert logged["problems"] == [f"{WARDENS_VIEW.name}: it's the same as {CHANGE_MANAGER.name}"]
    assert AUDIENCE not in json.dumps(logged)


# The entry point, `sds-change-manager`: it reads the settings file `--settings` names, and refuses
# to start on a bad one, naming it in one JSON log line, with exit code 2.


def started(path, commit_file, capsys):
    served = []
    code = main(["--settings", str(path)], commit_file=commit_file, serve=served.append)
    lines = capsys.readouterr().out.splitlines()
    return code, served, [json.loads(line) for line in lines]


def test_rule_20_the_entry_point_refuses_a_bad_setting_naming_it(
    settings_file, commit_file, capsys, marker
):
    path = settings_file(**{CHANGE_MANAGER_ADDRESS.name: f'"http://{marker}.example.test/x/"'})
    code, served, [logged] = started(path, commit_file, capsys)
    assert (code, served) == (2, [])
    assert logged["event"] == "Change Manager refuses to start on its settings"
    assert [problem.split(":")[0] for problem in logged["problems"]] == [
        CHANGE_MANAGER_ADDRESS.name
    ]
    assert marker not in json.dumps(logged)


def test_rule_20_the_entry_point_refuses_a_setting_its_parts_refuse_naming_it(
    settings_file, commit_file, capsys, marker
):
    address = "https://change-manager.example.test/health/live"
    path = settings_file(**{CHANGE_MANAGER_ADDRESS.name: f'"{address}"'})
    code, served, [logged] = started(path, commit_file, capsys)
    assert (code, served) == (2, [])
    assert [problem.split(":")[0] for problem in logged["problems"]] == [
        CHANGE_MANAGER_ADDRESS.name
    ]


@pytest.mark.parametrize(
    "address",
    [
        "https://{marker}.example.test",
        "http://{marker}",
        "{marker}.example.test",
        "{marker}:8000",
        "{marker}/works",
        "10.240.251.3",
    ],
)
def test_rule_20_an_instance_address_that_isnt_a_containers_name_refuses_naming_it(
    settings_file, commit_file, capsys, marker, address
):
    address = address.format(marker=marker)
    code, served, [logged] = started(
        settings_file(**{INSTANCE_ADDRESS.name: f'"{address}"'}), commit_file, capsys
    )
    assert (code, served) == (2, [])
    [said] = logged["problems"]
    assert said.startswith(f"{INSTANCE_ADDRESS.name}: it's outside what the code allows: ")
    assert marker not in json.dumps(logged)


def test_rule_20_a_missing_settings_file_refuses_the_start(tmp_path, commit_file, capsys):
    code, served, [logged] = started(tmp_path / "missing.toml", commit_file, capsys)
    assert (code, served) == (2, [])
    assert logged["problems"] == ["the configuration file is missing"]
