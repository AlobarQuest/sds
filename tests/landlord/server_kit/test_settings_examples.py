"""The example's settings and the settings tables match the code: what the kit makes of the example
for each part is read by that part's own reader, and each table row gives a setting that reader
declares, with the value the kit gives it."""

import re
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from kit_derived import (
    IMAGES_OWN,
    change_managers_settings,
    instances_settings,
    landlords_environment,
    read_settings,
)

from sds.change_manager.settings import (
    CHANGE_MANAGER_SETTINGS,
    LOGIN_SERVICE_END_SESSION,
    read_change_managers_settings,
)
from sds.change_manager.sign_in_parts import sign_in_parts
from sds.checks.base_images import PYTHON, read_base_images
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.heartbeat_settings import HEARTBEAT_SETTINGS
from sds.instance.outside import outside_parts
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS, read_the_instances_settings
from sds.instance.wiring import wire
from sds.intake.npm_settings import NPM_READ_EVERY
from sds.landlord.settings import READERS, WITH_DEFAULTS, settings_from
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE
from sds.watch_and_report.slower_reads import SLOWER_READ_EVERY
from tests.landlord.server_kit.conftest import EXAMPLE

# The settings the example gives in a comment, each with its default.
OPTIONAL = (NPM_READ_EVERY, SLOWER_READ_EVERY, *HEARTBEAT_SETTINGS)
ROOT = Path(__file__).parents[3]
# The table names the one home of this digest, and of the launch image, and copies neither.
PYTHON_DIGEST = read_base_images(ROOT)[PYTHON].digest
TABLE = ROOT / "docs" / "operations" / "dev-coolify-secrets-and-settings.md"
# A settings row: | `name` | `value` | ...
ROW = re.compile(r"\| `(?P<name>[A-Za-z_]+)` \| `(?P<value>[^`]+)` \|")


SETTINGS = read_settings(EXAMPLE)
# The two containers Coolify names, as the tables give them.
LANDLORD, RECORD = "landlord-placeholderserviceuuid01", "placeholderdatabaseuuid1"
GIVEN = {
    "instance": tomllib.loads(instances_settings(SETTINGS, LANDLORD, RECORD)),
    "change_manager": tomllib.loads(change_managers_settings(SETTINGS)),
    # An optional setting left out is given empty, and the table says it's unset.
    "landlord": {name: text for name, text in landlords_environment(SETTINGS).items() if text},
}


def _table():
    rows = {}
    for line in TABLE.read_text().splitlines():
        if found := ROW.match(line):
            assert found["name"] not in rows, f"{found['name']} is in the table twice"
            value = found["value"].replace("<digest>", PYTHON_DIGEST)
            value = value.replace("<launch image>", NPM_LAUNCH_IMAGE)
            rows[found["name"]] = tomllib.loads(f"value = {value}")["value"]
    return rows


def _nowhere():
    """An outbound guard whose sender never answers: building a part sends nothing."""

    def send(method, url, headers, body, timeout, largest_body=None):
        raise AssertionError("building a part sent a request")

    return Outbound(send, sleep=lambda _: None)


def test_the_instances_example_is_read_whole_and_wires_as_its_start_wires_it(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(instances_settings(SETTINGS, LANDLORD, RECORD))
    settings = read_the_instances_settings(path)
    assert set(settings.names) == {setting.name for setting in THE_INSTANCES_SETTINGS}
    outside = outside_parts(
        settings,
        token_file=tmp_path / "token",
        sdk=lambda *arguments: pytest.fail("building a part logged in"),
        outbound=_nowhere(),
        stop_file=tmp_path / "stop",
        landlord_credential_file=tmp_path / "credential",
    )
    credential = ChangeManagerCredential([fingerprint_of("made-up-credential")])
    wire(settings, outside, clock=lambda: datetime.now(UTC), credential=credential)


def test_change_managers_example_is_read_whole_and_builds_its_sign_in(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text(change_managers_settings(SETTINGS))
    settings = read_change_managers_settings(path)
    assert set(settings.names) == {setting.name for setting in CHANGE_MANAGER_SETTINGS}
    assert sign_in_parts(settings, _nowhere()).end_session_address is None


def test_change_managers_optional_setting_reaches_its_sign_in_and_is_the_tables(
    changed_settings, tmp_path
):
    name = LOGIN_SERVICE_END_SESSION.name
    given = change_managers_settings(
        read_settings(changed_settings((f"# {name} = ", f"{name} = ")))
    )
    path = tmp_path / "change-managers.toml"
    path.write_text(given)
    parts = sign_in_parts(read_change_managers_settings(path), _nowhere())
    assert parts.end_session_address == tomllib.loads(given)[name] == _table()[name]


def test_the_landlords_settings_are_read_whole_by_its_reader():
    settings_from(GIVEN["landlord"] | {IMAGES_OWN: "0" * 40})
    assert set(GIVEN["landlord"]) == {name for name, _ in READERS.values()} - {IMAGES_OWN}


@pytest.mark.parametrize("part", GIVEN)
def test_the_table_gives_each_setting_with_the_value_the_kit_gives(part):
    table = _table()
    for name, value in GIVEN[part].items():
        assert table.get(name) == value, f"{name} isn't in the table with the kit's value"


def test_the_table_gives_no_setting_the_code_doesnt_declare():
    declared = {s.name for s in (*THE_INSTANCES_SETTINGS, *CHANGE_MANAGER_SETTINGS)}
    declared |= {name for name, _ in READERS.values()}
    declared |= {name for name, _, _ in WITH_DEFAULTS.values()}
    assert set(_table()) <= declared


def test_the_landlords_optional_settings_in_the_example_are_its_defaults(changed_settings):
    names = (
        "SDS_LANDLORD_RELEASES_ADDRESS",
        "SDS_LANDLORD_RELEASE_LIMIT_SECONDS",
        "SDS_LANDLORD_CREDENTIAL_AGE_DAYS",
    )
    path = changed_settings(*((f"# {name} = ", f"{name} = ") for name in names))
    given = landlords_environment(read_settings(path))
    assert all(given[name] and landlords_environment(SETTINGS)[name] == "" for name in names)
    left_out = given | dict.fromkeys(names, "")
    commit = {IMAGES_OWN: "0" * 40}
    assert settings_from(given | commit) == settings_from(left_out | commit)
    # A service made before these settings gives the landlord none of them.
    before = {k: v for k, v in left_out.items() if "SDS_LANDLORD_RELEASE" not in k}
    assert settings_from(before | commit) == settings_from(left_out | commit)


def test_the_examples_optional_settings_are_read_when_theyre_given_and_are_the_defaults(
    changed_settings, tmp_path
):
    names = tuple(setting.name for setting in OPTIONAL)
    path = changed_settings(*((f"# {name} = ", f"{name} = ") for name in names))
    given = instances_settings(read_settings(path), LANDLORD, RECORD)
    assert set(names) <= tomllib.loads(given).keys() - GIVEN["instance"].keys()
    placed = tmp_path / "settings.toml"
    placed.write_text(given)
    settings = read_the_instances_settings(placed)
    for setting in OPTIONAL:
        assert settings.value_of(setting) == setting.default
