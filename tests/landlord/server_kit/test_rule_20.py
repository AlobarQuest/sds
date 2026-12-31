"""Rule 20, the kit's part: a bad setting is refused by its name, never with its value, and nothing
is made."""

import json

import pytest
from kit import main
from kit_derived import read_settings

from sds.instance.settings import SettingsRefusedError
from tests.landlord.server_kit.conftest import EXAMPLE


def refused(path):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(path)
    return refusal.value.problems


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        ('name = "testclient"', 'name = "Not A Name"', "client.name"),
        ('name = "testclient"', 'name = "3m"', "client.name"),
        ('name = "testclient"', 'name = "landlord"', "client.name"),
        (
            "bitwarden_time_limit = 30",
            "bitwarden_time_limit = 2026-01-01",
            "instance.bitwarden_time_limit",
        ),
        ('name = "testclient"', 'name = "landlord-two"', "client.name"),
        ('app_hosts = ["member.example.test"]', 'app_hosts = ["Not.Lower"]', "client.app_hosts"),
        ('reserved_range = "10.240.0.0/16"', 'reserved_range = "8.8.0.0/16"', "reserved_range"),
        ('apps_subnet = "10.240.250.0/24"', 'apps_subnet = "10.241.0.0/24"', "server.apps_subnet"),
        (
            'apps_subnet = "10.240.250.0/24"',
            'apps_subnet = "10.240.250.1/24"',
            "server.apps_subnet",
        ),
        ('apps_subnet = "10.240.250.0/24"\n', "", "server.apps_subnet"),
        (
            'instance_subnet = "10.240.251.0/24"',
            'instance_subnet = "10.240.250.0/25"',
            "server.instance_subnet",
        ),
        ("probe_port = 22", 'probe_port = "22"', "server.probe_port"),
        ('host = "coolify.example.test"', 'host = "https://coolify"', "coolify.host"),
        ('proxy = "coolify-proxy"\n', "", "server.proxy"),
        ("[share]", "[shares]", "share"),
        ("[limits.record]", "[limits.recorder]", "limits.record"),
        ('kit_token_file = "/root/', 'kit_token_file = "root/', "secrets.kit_token_file"),
        ('SDS_LANDLORD_READ_MIB = "2048"\n', "", "SDS_LANDLORD_READ_MIB"),
        ('SDS_LANDLORD_READ_SECONDS = "120"', 'SDS_LANDLORD_READ_SECONDS = "x"', "READ_SECONDS"),
        ("bitwarden_time_limit = 30\n", "", "instance: bitwarden_time_limit"),
        ("record_connect_time_limit = 10\n", "", "instance: record_connect_time_limit"),
        (
            "record_statement_time_limit = 30",
            "record_statement_time_limit = 0",
            "instance: record_statement_time_limit",
        ),
        ("pass_every = 30", 'pass_every = 30\nclient_name = "x"', "instance.client_name"),
        (
            'login_service_token = "https://id',
            'login_service_token = "http://id',
            "change_manager: login_service_token",
        ),
        (
            '# login_service_end_session = "https://id',
            'login_service_end_session = "http://id',
            "change_manager: login_service_end_session",
        ),
        ("installation = 1", "installation = 0", "client: "),
        (
            'app_hosts = ["member.example.test"]',
            'app_hosts = ["change-manager.example.test"]',
            "client: clients.testclient.public_names.apps",
        ),
        (
            'app_hosts = ["member.example.test"]',
            'app_hosts = ["id.example.test"]',
            "client: clients.testclient.public_names.apps",
        ),
    ],
)
def test_rule_20_a_bad_setting_is_refused_by_name(changed_settings, old, new, named):
    problems = refused(changed_settings((old, new)))
    assert any(named in problem for problem in problems), problems


def test_rule_20_every_bad_setting_is_named_at_once_and_no_value_is_repeated(changed_settings):
    problems = refused(
        changed_settings(
            ('proxy = "coolify-proxy"', 'proxy = "Zz-Marker"'),
            ("probe_port = 22", "probe_port = 77777"),
        )
    )
    assert {problem.partition(":")[0] for problem in problems} == {
        "server.proxy",
        "server.probe_port",
    }
    assert "Zz-Marker" not in str(problems) and "77777" not in str(problems)


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        ("published_port = 443", "published_port = 22", "server.published_port"),
        ('"169.254.169.254"', '"192.0.2.10"', "server.private_address"),
        ('"169.254.169.254"', '"10.240.9.1"', "server.private_address"),
        ('"169.254.169.254"', '"8.8.8.8"', "SDS_LANDLORD_PRIVATE_ADDRESS"),
        ('"1.0.0.1"]', '"192.168.0.1"]', "SDS_LANDLORD_LAUNCH_DNS"),
        ('launch_subnet = "10.240.0.0/17"', 'launch_subnet = "10.240.0.0/16"', "overlaps"),
        ('served_here = ["id.example.test"]', 'served_here = ["Not.Lower"]', "server.served_here"),
    ],
)
def test_rule_20_what_the_firewall_and_its_probe_need_is_checked(changed_settings, old, new, named):
    problems = refused(changed_settings((old, new)))
    assert problems and all("server." in each or named in each for each in problems)
    assert any(named in each for each in problems)


def test_rule_20_the_example_is_read_whole():
    assert read_settings(EXAMPLE).name == "testclient"


def test_rule_20_a_refused_file_makes_nothing_and_names_the_setting(
    changed_settings, capsys, tmp_path
):
    path = changed_settings(("probe_port = 22", "probe_port = 0"))

    def never(settings):
        raise AssertionError("the kit was built on refused settings")

    assert main([str(path)], kit_for=never, user=lambda: 0, lock=tmp_path / "lock") == 1
    [line] = capsys.readouterr().out.splitlines()
    assert json.loads(line)["problems"] == ["server.probe_port: it's of the wrong shape"]


def test_rule_20_a_file_that_isnt_there_or_isnt_toml_is_refused(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("not toml [")
    for path in (tmp_path / "missing.toml", bad):
        [problem] = refused(path)
        assert "can't be read" in problem
