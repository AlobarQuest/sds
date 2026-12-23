"""The landlord's settings, read from its environment once at start. A start with a setting missing
or of the wrong shape is refused, naming each bad setting and never its value."""

import json
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

import pytest

from sds.landlord.__main__ import main
from sds.landlord.backup_settings import (
    DEFAULT_DUMP_BYTES,
    DEFAULT_DUMP_SECONDS,
    DEFAULT_RETENTION_DAYS,
)
from sds.landlord.client_names import ClientHosts, ClientNames
from sds.landlord.docker import MIB
from sds.landlord.launches import DEFAULT_READ_CAPS
from sds.landlord.settings import (
    DEFAULT_LOGS_CAPS,
    DEFAULT_PROXY,
    SettingError,
    Settings,
    settings_from,
)
from tests.landlord.conftest import BUILT_FROM, PROBE_IMAGE

CLIENT_NAMES_SETTING = json.dumps(
    {
        "client-a": {
            "change_manager": ["change-manager-a.example.test"],
            "apps": ["web-a.example.test"],
        }
    }
)
GOOD = {
    "SDS_LANDLORD_COMMIT": BUILT_FROM,
    "SDS_LANDLORD_CLIENTS": "/made-up/clients.toml",
    "SDS_LANDLORD_CREDENTIAL_HASHES": "/made-up/hashes.json",
    "SDS_LANDLORD_GITHUB_APP_ID": "12345",
    "SDS_LANDLORD_GITHUB_APP_KEY_FILE": "/made-up/app-key",
    "SDS_LANDLORD_COOLIFY_HOST": "coolify.example.test",
    "SDS_LANDLORD_COOLIFY_TOKEN_FILE": "/made-up/coolify-token",
    "SDS_LANDLORD_DOCKER_SOCKET": "/made-up/docker.sock",
    "SDS_LANDLORD_STATE": "/made-up/state",
    "SDS_LANDLORD_LAUNCH_RANGE": "10.240.0.0/16",
    "SDS_LANDLORD_SERVER_ADDRESS": "10.0.0.1",
    "SDS_LANDLORD_PROBE_PORT": "443",
    "SDS_LANDLORD_PUBLISHED_PORT": "8443",
    "SDS_LANDLORD_PRIVATE_ADDRESS": "169.254.169.254",
    "SDS_LANDLORD_PRIVATE_PORT": "80",
    "SDS_LANDLORD_LAUNCH_DNS": '["1.1.1.1", "1.0.0.1"]',
    "SDS_LANDLORD_SERVED_HERE": '["id.example.test"]',
    "SDS_LANDLORD_PROBE_IMAGE": PROBE_IMAGE,
    "SDS_LANDLORD_CLIENT_NAMES": CLIENT_NAMES_SETTING,
}


def test_good_settings_are_read_and_the_proxy_has_a_default():
    settings = settings_from(GOOD)
    assert settings == Settings(
        commit=BUILT_FROM,
        clients=Path("/made-up/clients.toml"),
        hashes=Path("/made-up/hashes.json"),
        github_app_id="12345",
        github_app_key=Path("/made-up/app-key"),
        coolify_host="coolify.example.test",
        coolify_token=Path("/made-up/coolify-token"),
        docker_socket=Path("/made-up/docker.sock"),
        state=Path("/made-up/state"),
        launch_range=IPv4Network("10.240.0.0/16"),
        server_address=IPv4Address("10.0.0.1"),
        probe_port=443,
        published_port=8443,
        private_address=IPv4Address("169.254.169.254"),
        private_port=80,
        launch_dns=("1.1.1.1", "1.0.0.1"),
        served_here=("id.example.test",),
        probe_image=PROBE_IMAGE,
        logs_lines=DEFAULT_LOGS_CAPS.most_lines,
        logs_bytes=DEFAULT_LOGS_CAPS.most_bytes,
        read_mib=DEFAULT_READ_CAPS.most_bytes // MIB,
        read_entries=DEFAULT_READ_CAPS.most_entries,
        read_seconds=DEFAULT_READ_CAPS.seconds,
        client_names=ClientNames(
            {"client-a": ClientHosts(("change-manager-a.example.test",), ("web-a.example.test",))}
        ),
        proxy=DEFAULT_PROXY,
        backup_bytes=DEFAULT_DUMP_BYTES,
        backup_seconds=DEFAULT_DUMP_SECONDS,
        backup_retention_days=DEFAULT_RETENTION_DAYS,
    )
    assert settings_from(GOOD | {"SDS_LANDLORD_PROXY": "other-proxy"}).proxy == "other-proxy"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SDS_LANDLORD_COMMIT", BUILT_FROM[:7]),
        ("SDS_LANDLORD_COMMIT", None),
        ("SDS_LANDLORD_CLIENTS", "relative.toml"),
        ("SDS_LANDLORD_CREDENTIAL_HASHES", None),
        ("SDS_LANDLORD_GITHUB_APP_ID", "app"),
        ("SDS_LANDLORD_GITHUB_APP_KEY_FILE", ""),
        ("SDS_LANDLORD_COOLIFY_HOST", "https://coolify.example.test"),
        ("SDS_LANDLORD_COOLIFY_TOKEN_FILE", None),
        ("SDS_LANDLORD_DOCKER_SOCKET", "docker.sock"),
        ("SDS_LANDLORD_STATE", None),
        ("SDS_LANDLORD_LAUNCH_RANGE", "8.8.0.0/16"),
        ("SDS_LANDLORD_LAUNCH_RANGE", "10.240.0.0/30"),
        ("SDS_LANDLORD_LAUNCH_RANGE", "fd00::/64"),
        ("SDS_LANDLORD_LAUNCH_RANGE", "ten"),
        ("SDS_LANDLORD_SERVER_ADDRESS", "server.example.test"),
        ("SDS_LANDLORD_SERVER_ADDRESS", "::1"),
        ("SDS_LANDLORD_PROBE_PORT", "0"),
        ("SDS_LANDLORD_PUBLISHED_PORT", None),
        ("SDS_LANDLORD_PRIVATE_ADDRESS", "8.8.8.8"),
        ("SDS_LANDLORD_PRIVATE_ADDRESS", None),
        ("SDS_LANDLORD_PRIVATE_PORT", "65536"),
        ("SDS_LANDLORD_LAUNCH_DNS", "[]"),
        ("SDS_LANDLORD_LAUNCH_DNS", '["10.0.0.53"]'),
        ("SDS_LANDLORD_LAUNCH_DNS", '["1.1.1.1", "dns.example.test"]'),
        ("SDS_LANDLORD_SERVED_HERE", None),
        ("SDS_LANDLORD_SERVED_HERE", '["https://id.example.test"]'),
        ("SDS_LANDLORD_PROBE_IMAGE", "registry.example.test/made-up/probe:3.12"),
        ("SDS_LANDLORD_CLIENT_NAMES", None),
        ("SDS_LANDLORD_CLIENT_NAMES", "landlord.example.test"),
        ("SDS_LANDLORD_CLIENT_NAMES", '{"c": {"change_manager": ["*.example.test"], "apps": []}}'),
        ("SDS_LANDLORD_CLIENT_NAMES", '{"c": {"change_manager": []}}'),
        ("SDS_LANDLORD_CLIENT_NAMES", '{"A": {"change_manager": [], "apps": []}}'),
        ("SDS_LANDLORD_CLIENT_NAMES", '{"c": {"change_manager": [], "app": []}}'),
        ("SDS_LANDLORD_PROXY", "Coolify Proxy"),
    ],
)
def test_a_setting_missing_or_of_the_wrong_shape_is_named(name, value):
    given = {k: v for k, v in (GOOD | {name: value}).items() if v is not None}
    with pytest.raises(SettingError) as raised:
        settings_from(given)
    assert raised.value.settings == (name,)


def test_a_start_with_bad_settings_is_refused_naming_them_and_never_their_values(capfd):
    secret_looking = "made-up-value-that-isnt-a-port"
    assert main(GOOD | {"SDS_LANDLORD_PROBE_PORT": secret_looking}) == 2
    out = capfd.readouterr().out
    assert json.loads(out)["settings"] == ["SDS_LANDLORD_PROBE_PORT"]
    assert secret_looking not in out
