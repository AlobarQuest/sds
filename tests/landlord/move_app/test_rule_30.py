"""Rule 30: the approval, and each reply of Coolify's and Docker's that a move goes by, is checked
before it's used, and what's wrong with it never quotes it."""

import json
from ipaddress import IPv4Address

import pytest

from sds.landlord.approval_file import LARGEST, ApprovalError, Named, approval_from
from sds.landlord.coolify import Coolify
from sds.landlord.docker import API
from sds.landlord.docker_moving import DockerForMoves
from sds.landlord.setups import AppSetup, DatabaseSetup, Deployments, HealthCheck, Limits
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import FakeSender, Placed, json_reply, outbound
from tests.landlord.move_app.conftest import DATABASES_SETUP, OLD, SETUP

MARKER = "zz-made-up-marker"
APPROVED = {
    "client": "client-a",
    "list_fingerprint": "1d" * 32,
    "proposal_fingerprint": "2e" * 32,
    "app": {"name": "shop-web", "uuid": "newappuuid1"},
    "databases": [{"name": "shop-data", "uuid": "newdbuuid1"}],
}
ID = "0a" * 32


def test_rule_30_an_approval_of_its_shape_is_read():
    approval = approval_from(json.dumps(APPROVED).encode())
    assert approval.app == Named("shop-web", "newappuuid1")
    assert approval.databases == (Named("shop-data", "newdbuuid1"),)
    assert approval.asked.databases == ("newdbuuid1",)


@pytest.mark.parametrize(
    "given",
    [
        b"",
        b"not JSON",
        json.dumps([APPROVED]).encode(),
        json.dumps({**APPROVED, MARKER: 1}).encode(),
        json.dumps({k: v for k, v in APPROVED.items() if k != "app"}).encode(),
        b'{"client": "client-a", ' + json.dumps(APPROVED).encode()[1:],
        b" " * (LARGEST + 1) + json.dumps(APPROVED).encode(),
        *(
            json.dumps({**APPROVED, key: value}).encode()
            for key, value in [
                ("client", f"../{MARKER}"),
                ("client", 1),
                ("list_fingerprint", MARKER),
                ("proposal_fingerprint", None),
                ("app", MARKER),
                ("app", {"name": "shop-web", "uuid": f"../{MARKER}"}),
                ("app", {"name": "shop-web"}),
                ("databases", {"name": "shop-data", "uuid": "newdbuuid1"}),
                ("databases", [{"name": "shop-web", "uuid": "newdbuuid1"}]),
                ("databases", [{"name": "shop-data", "uuid": "newappuuid1"}]),
                ("databases", [{"name": "shop-data", "uuid": "newdbuuid1", "more": MARKER}]),
            ]
        ),
    ],
)
def test_rule_30_an_approval_not_of_its_shape_is_refused_without_quoting_it(given):
    with pytest.raises(ApprovalError) as refused:
        approval_from(given)
    assert MARKER not in str(refused.value)


def _coolify(*replies):
    sender = FakeSender(*replies)
    return Coolify("coolify.example.test", Placed("made-up-token"), outbound(sender)), sender


def _changed(given, key, value):
    changed = json.loads(json.dumps(given))
    (changed["settings"] if key in changed.get("settings", {}) else changed)[key] = value
    return changed


def test_rule_30_how_an_app_is_set_is_read():
    coolify, _ = _coolify(json_reply(200, SETUP))
    assert coolify.app_setup("newappuuid1") == AppSetup(
        pin="HEAD",
        limits=Limits(500, 256),
        health=HealthCheck("/health", 200),
        has_previews=False,
        has_a_fixed_name=False,
        has_a_fixed_address=False,
        has_host_entries=False,
        publishes_a_port=False,
        has_more_names=False,
        deploys_on_a_push=False,
    )


@pytest.mark.parametrize(
    ("cpus", "memory", "limits"),
    [
        ("0", "0", (0, 0)),
        ("1.5", "1g", (1500, 1024)),
        (".25", "512M", (250, 512)),
        ("2", "268435456", (2000, 256)),
        ("0.0001", "1k", (1, 1)),
    ],
)
def test_rule_30_a_limit_is_read_as_docker_takes_it(cpus, memory, limits):
    given = DATABASES_SETUP | {"limits_cpus": cpus, "limits_memory": memory}
    coolify, _ = _coolify(json_reply(200, given))
    assert coolify.database_setup("newdbuuid1") == DatabaseSetup(Limits(*limits), False, False)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("git_commit_sha", f"{MARKER} x"),
        ("git_commit_sha", None),
        ("limits_cpus", MARKER),
        ("limits_cpus", 1),
        ("limits_memory", f"1{MARKER}"),
        ("health_check_enabled", None),
        ("health_check_type", MARKER),
        ("health_check_path", MARKER),
        ("health_check_return_code", "200"),
        ("ports_mappings", [MARKER]),
        ("is_preview_deployments_enabled", 0),
        ("custom_container_name_prefix", 1),
        ("settings", MARKER),
    ],
)
def test_rule_30_a_setup_not_of_its_shape_fails_without_quoting_it(key, value):
    coolify, _ = _coolify(json_reply(200, _changed(SETUP, key, value)))
    with pytest.raises(VendorFailed) as failed:
        coolify.app_setup("newappuuid1")
    assert MARKER not in str(failed.value)


@pytest.mark.parametrize(
    ("statuses", "found"),
    [
        ([], Deployments(False, None)),
        (["finished", "failed"], Deployments(False, "finished")),
        (["queued", "finished"], Deployments(True, "queued")),
        (["finished", "in_progress"], Deployments(True, "finished")),
    ],
)
def test_rule_30_the_latest_deployments_are_read_without_their_logs(statuses, found):
    listed = [{"status": each, "logs": MARKER} for each in statuses]
    coolify, sender = _coolify(json_reply(200, {"count": 9, "deployments": listed}))
    assert coolify.deployments("newappuuid1") == found
    [sent] = sender.sent
    assert sent.url.endswith("/api/v1/deployments/applications/newappuuid1?take=5")


@pytest.mark.parametrize("given", [{}, {"deployments": MARKER}, {"deployments": [{"status": "x"}]}])
def test_rule_30_deployments_not_of_their_shape_fail(given):
    coolify, _ = _coolify(json_reply(200, given))
    with pytest.raises(VendorFailed):
        coolify.deployments("newappuuid1")


def test_rule_30_a_pin_is_set_with_nothing_started():
    coolify, sender = _coolify(json_reply(200, {"uuid": "newappuuid1"}))
    coolify.pin("newappuuid1", "HEAD")
    [sent] = sender.sent
    assert (sent.method, json.loads(sent.body)) == ("PATCH", {"git_commit_sha": "HEAD"})


def _inspected(**changed):
    given = {
        "Id": ID,
        "Name": "/newappuuid1-20261215T200000",
        "Image": "sha256:" + "12" * 32,
        "Config": {"Image": "newappuuid1:made-up", "Labels": {}, "Env": [f"KEY={MARKER}"]},
        "State": {"Running": True, "Health": {"Status": "healthy"}},
        "HostConfig": {"NanoCpus": 500_000_000, "Memory": 256 * 1024**2, "PortBindings": {}},
        "NetworkSettings": {"Networks": {"coolify": {"Aliases": ["shop"]}}},
    }
    return 200, json.dumps(given | changed).encode()


def test_rule_30_how_a_container_stands_is_read(docker_api):
    docker_api.replies.append(_inspected())
    stood = DockerForMoves(docker_api.path).stood(ID)
    assert stood is not None
    assert (stood.health, stood.limits, stood.publishes_a_port) == (
        "healthy",
        Limits(500, 256),
        False,
    )
    assert stood.names == {"shop", "newappuuid1-20261215T200000"}
    assert (stood.is_told(MARKER), MARKER in repr(stood)) == (True, False)


def test_rule_30_a_port_a_container_publishes_and_no_health_check_are_seen(docker_api):
    host = {"NanoCpus": 0, "Memory": 0, "PortBindings": {"80/tcp": [{"HostPort": "8080"}]}}
    docker_api.replies.append(_inspected(HostConfig=host, State={"Running": True}))
    stood = DockerForMoves(docker_api.path).stood(ID)
    assert stood is not None
    assert (stood.publishes_a_port, stood.health, stood.limits.are_set) == (True, "", False)


@pytest.mark.parametrize(
    "changed",
    [
        {"HostConfig": {}},
        {"HostConfig": None},
        {"Config": {"Labels": {}, "Env": MARKER}},
        {"NetworkSettings": {"Networks": {"coolify": {"Aliases": MARKER}}}},
        {"NetworkSettings": {"Networks": {"coolify": MARKER}}},
        {"NetworkSettings": {"Networks": {"coolify": None}}},
        {"State": None},
    ],
)
def test_rule_30_a_container_not_of_its_shape_fails(docker_api, changed):
    docker_api.replies.append(_inspected(**changed))
    with pytest.raises(VendorFailed) as failed:
        DockerForMoves(docker_api.path).stood(ID)
    assert MARKER not in str(failed.value)


def test_rule_30_a_move_is_refused_when_a_containers_names_cant_be_read(
    moving, docker_api, monkeypatch
):
    docker_api.replies.append(_inspected(NetworkSettings={"Networks": {"coolify": MARKER}}))
    others, read = moving.docker.stood, DockerForMoves(docker_api.path).stood
    monkeypatch.setattr(moving.docker, "stood", lambda i: read(i) if i == OLD else others(i))
    said = moving.refused()
    assert "its containers couldn't be checked: Docker doesn't say the container's names" in said
    assert MARKER not in said


def test_rule_30_a_networks_containers_are_read_with_their_addresses(docker_api):
    listed = {ID: {"IPv4Address": "10.0.1.4/24"}, "0b" * 32: {"IPv4Address": ""}}
    docker_api.replies.append((200, json.dumps({"Containers": listed}).encode()))
    found = DockerForMoves(docker_api.path).members("coolify")
    assert found == {ID: IPv4Address("10.0.1.4"), "0b" * 32: None}
    [(method, path, _)] = docker_api.asked
    assert (method, path) == ("GET", f"{API}/networks/coolify")


def test_rule_30_a_network_that_doesnt_list_its_containers_fails(docker_api):
    docker_api.replies.append((200, b"{}"))
    with pytest.raises(VendorFailed):
        DockerForMoves(docker_api.path).members("coolify")


def test_rule_30_a_container_that_isnt_there_is_none(docker_api):
    docker_api.replies.append((404, b"{}"))
    assert DockerForMoves(docker_api.path).stood(ID) is None
