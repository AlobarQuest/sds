"""The dev run's example settings and the runbook's settings table match the code: each example is
read by the reader that reads the real file, and each table row gives a setting that reader
declares, with the example's value."""

import re
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sds.change_manager.settings import CHANGE_MANAGER_SETTINGS, read_change_managers_settings
from sds.change_manager.sign_in_parts import sign_in_parts
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.outside import outside_parts
from sds.instance.the_instances_settings import THE_INSTANCES_SETTINGS, read_the_instances_settings
from sds.instance.wiring import wire
from sds.landlord.clients import read_clients
from sds.landlord.settings import READERS, settings_from
from tests.landlord.dev_kit.conftest import KIT

TABLE = Path(__file__).parents[3] / "docs" / "operations" / "dev-coolify-secrets-and-settings.md"
# A settings row: | `name` | `value` | ...
ROW = re.compile(r"\| `(?P<name>[A-Za-z_]+)` \| `(?P<value>[^`]+)` \|")


def _example(name):
    return tomllib.loads((KIT / name).read_text())


def _table():
    rows = {}
    for line in TABLE.read_text().splitlines():
        if found := ROW.match(line):
            assert found["name"] not in rows, f"{found['name']} is in the table twice"
            rows[found["name"]] = tomllib.loads(f"value = {found['value']}")["value"]
    return rows


def _nowhere():
    """An outbound guard whose sender never answers: building a part sends nothing."""

    def send(method, url, headers, body, timeout, largest_body=None):
        raise AssertionError("building a part sent a request")

    return Outbound(send, sleep=lambda _: None)


def test_the_instances_example_is_read_whole_and_wires_as_its_start_wires_it(tmp_path):
    settings = read_the_instances_settings(KIT / "instance.settings.example.toml")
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


def test_change_managers_example_is_read_whole_and_builds_its_sign_in():
    settings = read_change_managers_settings(KIT / "change_manager.settings.example.toml")
    assert set(settings.names) == {setting.name for setting in CHANGE_MANAGER_SETTINGS}
    sign_in_parts(settings, _nowhere())


def test_the_landlords_example_is_read_whole_by_its_reader():
    environment = _example("landlord.environment.example.toml")
    settings_from(environment)
    assert set(environment) == {name for name, _ in READERS.values()}


def test_the_landlords_list_example_is_read_whole_by_its_reader():
    clients = read_clients(KIT / "clients.example.toml")
    assert set(clients) == {_example("instance.settings.example.toml")["client_name"]}


@pytest.mark.parametrize(
    "example",
    [
        "instance.settings.example.toml",
        "change_manager.settings.example.toml",
        "landlord.environment.example.toml",
    ],
)
def test_the_runbooks_table_gives_each_setting_with_the_examples_value(example):
    table = _table()
    for name, value in _example(example).items():
        assert table.get(name) == value, f"{name} isn't in the table with the example's value"


def test_the_runbooks_table_gives_no_setting_the_code_doesnt_declare():
    declared = {s.name for s in (*THE_INSTANCES_SETTINGS, *CHANGE_MANAGER_SETTINGS)}
    declared |= {name for name, _ in READERS.values()}
    assert set(_table()) <= declared
