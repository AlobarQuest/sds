"""Rule 30, the takeover's part: each of Coolify's replies is checked before it's used, a file's
content is never taken, and a failure never quotes the reply."""

import pytest

from sds.landlord.coolify import Coolify
from sds.landlord.vendors import AppPlace, AppStorage, VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound

APP = "newappuuid1"
MARKER = "zz-coolify-marker"
VOLUME = {"name": "data", "mount_path": "/data", "host_path": None}
FILE = {"fs_path": "/srv/x", "mount_path": "/x", "is_directory": True}


def asked(what, status, body):
    """What `what` gives for the reply, and the one request it sent."""
    sender = FakeSender(json_reply(status, body))
    coolify = Coolify("coolify.example.test", Placed("made-up-coolify-token"), outbound(sender))
    given = getattr(coolify, what)(APP)
    [sent] = sender.sent
    assert (sent.method, sent.body) == ("GET", b"")
    return given, sent.url.removeprefix("https://coolify.example.test/api/v1/applications/")


@pytest.mark.parametrize(
    ("given", "domains"),
    [
        (None, ()),
        ("", ()),
        ("https://b.example.test:8080/x,http://a.example.test", ("http://a.example.test",)),
    ],
)
def test_rule_30_an_apps_domains_are_read_in_one_order(given, domains):
    read, path = asked("app_domains", 200, {"fqdn": given})
    assert (read[:1], path) == (domains, APP)


def test_rule_30_an_apps_storage_is_read_without_a_files_content():
    reply = {
        "persistent_storages": [VOLUME],
        "file_storages": [FILE | {"content": MARKER}],
    }
    read, path = asked("app_storage", 200, reply)
    assert path == f"{APP}/storages"
    assert read == (
        AppStorage("volume", "data", "/data", None),
        AppStorage("folder", "", "/x", "/srv/x"),
    )
    assert MARKER not in repr(read)


def test_rule_30_an_apps_places_are_its_networks_and_servers():
    reply = [{"network": "coolify", "server_uuid": "serveruuid1", "is_primary": True}]
    read, path = asked("app_places", 200, reply)
    assert (read, path) == ((AppPlace("coolify", "serveruuid1"),), f"{APP}/destinations")


def test_rule_30_a_hidden_value_is_said_and_no_value_is_shown():
    reply = [{"key": "A", "value": MARKER}, {"key": "B"}, {"key": "B", "is_preview": True}]
    read, path = asked("app_variables", 200, reply)
    assert (read.names, read.hidden, path) == (("A", "B"), frozenset({"B"}), f"{APP}/envs")
    assert MARKER not in repr(read)


@pytest.mark.parametrize(
    ("given", "value"),
    [
        ({"real_value": "'made up'", "is_literal": True}, "made up"),
        ({"real_value": "'made up'", "is_multiline": True}, "made up"),
        ({"real_value": "made up", "is_literal": True}, "made up"),
        ({"real_value": "'made up'", "is_literal": False}, "'made up'"),
        ({"real_value": None}, "as saved"),
    ],
)
def test_rule_30_the_hostings_own_quotes_arent_part_of_a_value(given, value):
    read, _ = asked("app_variables", 200, [{"key": "A", "value": "as saved"} | given])
    assert read.settings.values == {"A": value}


@pytest.mark.parametrize(
    ("what", "body"),
    [
        ("app_name", {"name": f"{MARKER}\n"}),
        ("app_name", {}),
        ("app_domains", {}),
        ("app_domains", {"fqdn": [MARKER]}),
        ("app_domains", {"fqdn": f"https://u:{MARKER}@a.example.test"}),
        ("app_domains", {"fqdn": f"https://a.example.test?x={MARKER}"}),
        ("app_domains", {"fqdn": None, "build_pack": "dockercompose"}),
        ("app_storage", {"persistent_storages": [VOLUME]}),
        ("app_storage", {"persistent_storages": [MARKER], "file_storages": []}),
        ("app_storage", {"persistent_storages": [VOLUME | {"name": None}], "file_storages": []}),
        ("app_storage", {"persistent_storages": [], "file_storages": [FILE | {"fs_path": "\n"}]}),
        (
            "app_storage",
            {"persistent_storages": [], "file_storages": [FILE | {"fs_path": "/\ud800"}]},
        ),
        ("app_storage", {"persistent_storages": [], "file_storages": [{"fs_path": MARKER}]}),
        ("app_places", []),
        ("app_places", [{"network": f"{MARKER} x", "server_uuid": "serveruuid1"}]),
        ("app_places", [{"network": "coolify", "server_uuid": None}]),
        ("app_variables", {"key": MARKER}),
        ("app_variables", [{"key": f"{MARKER} x", "value": MARKER}]),
        ("app_variables", [{"key": "A", "value": MARKER}, {"key": "A", "value": MARKER}]),
    ],
)
def test_rule_30_a_reply_not_of_its_shape_fails_without_quoting_it(what, body):
    with pytest.raises(VendorFailed) as failed:
        asked(what, 200, body)
    assert MARKER not in str(failed.value)
