"""The Docker adapter, over a real Unix socket against a fake of Docker's Engine API: each call's
method and path, what it reads from Docker's reply, and Docker failing as `VendorFailed`, never
holding Docker's text."""

import base64
import io
import json
import os
import struct
import tarfile
import tempfile
from ipaddress import IPv4Address

import pytest

from sds.landlord.docker import API, ERRORS_CAP, Docker
from sds.landlord.vendors import Executed, NewContainer, PastCap, PathKind, VendorFailed
from tests.landlord.conftest import PINNED_IMAGE


def frames(*parts):
    return b"".join(struct.pack(">BxxxL", stream, len(data)) + data for stream, data in parts)


def stat(mode):
    return base64.b64encode(json.dumps({"name": "x", "mode": mode}).encode()).decode()


def test_an_exec_gives_both_streams_end_and_its_exit_code(docker_api):
    docker_api.replies += [
        (201, b'{"Id": "abc123"}'),
        (200, frames((1, b"out "), (2, b"err "), (1, b"end"))),
        (200, b'{"ExitCode": 3, "Running": false}'),
    ]
    executed = Docker(docker_api.path).execute("launch-x", ["make", "test"], "/work", 30, 7)
    assert (executed.exit_code, executed.output, executed.cut) == (3, b"err end", True)
    created = json.loads(docker_api.asked[0][2])
    assert created["Cmd"] == ["make", "test"] and created["WorkingDir"] == "/work"
    assert [path for _, path, _ in docker_api.asked] == [
        f"{API}/containers/launch-x/exec",
        f"{API}/exec/abc123/start",
        f"{API}/exec/abc123/json",
    ]


@pytest.mark.parametrize(
    ("mode", "kind"),
    [
        (0o644, PathKind.FILE),
        ((1 << 31) | 0o755, PathKind.FOLDER),
        ((1 << 27) | 0o777, PathKind.SYMLINK),
        ((1 << 24), PathKind.OTHER),
    ],
)
def test_a_paths_kind_is_read_from_dockers_stat_without_following_it(docker_api, mode, kind):
    docker_api.replies.append((200, b"", [("X-Docker-Container-Path-Stat", stat(mode))]))
    assert Docker(docker_api.path).kind("launch-x", "/work/a b") is kind
    assert docker_api.asked[0][:2] == (
        "HEAD",
        f"{API}/containers/launch-x/archive?path=%2Fwork%2Fa+b",
    )


def test_nothing_at_a_path_is_none(docker_api):
    docker_api.replies.append((404, b""))
    assert Docker(docker_api.path).kind("launch-x", "/work/missing") is None


def test_a_launch_that_isnt_there_is_none_and_one_that_is_gives_its_labels(docker_api):
    inspected = {
        "Id": "0a" * 32,
        "Name": "/launch-x",
        "Config": {"Labels": {"sds.landlord": "launch"}, "Image": PINNED_IMAGE},
        "NetworkSettings": {"Networks": {"launch-x": {}}},
    }
    docker_api.replies += [(404, b"{}"), (200, json.dumps(inspected).encode())]
    docker = Docker(docker_api.path)
    assert docker.inspect("launch-x") is None
    found = docker.inspect("launch-x")
    assert found is not None
    assert (found.id, found.name, found.labels, found.networks, found.image) == (
        "0a" * 32,
        "launch-x",
        {"sds.landlord": "launch"},
        ("launch-x",),
        PINNED_IMAGE,
    )


def test_a_containers_address_is_read_on_the_one_network_named(docker_api):
    networks = {"client-a-apps": {"IPAddress": "10.240.250.2"}, "other": {"IPAddress": ""}}
    inspected = json.dumps({"NetworkSettings": {"Networks": networks}}).encode()
    docker_api.replies += [(200, inspected), (200, inspected), (200, inspected), (404, b"{}")]
    docker = Docker(docker_api.path)
    assert docker.address_on("coolify-proxy", "client-a-apps") == IPv4Address("10.240.250.2")
    assert docker.address_on("coolify-proxy", "other") is None
    assert docker.address_on("coolify-proxy", "client-b-apps") is None
    assert docker.address_on("coolify-proxy", "client-a-apps") is None
    assert docker_api.asked[0][:2] == ("GET", f"{API}/containers/coolify-proxy/json")


def test_an_archive_is_put_owned_by_the_containers_user_and_read_back_as_a_stream(docker_api):
    archived = io.BytesIO()
    with tarfile.open(fileobj=archived, mode="w") as tar:
        tar.addfile(tarfile.TarInfo("work"))
    docker_api.replies += [(200, b""), (200, archived.getvalue())]
    docker = Docker(docker_api.path)
    docker.put_archive("launch-x", "/work", b"tar")
    with docker.archive("launch-x", "/work") as stream:
        assert stream.read() == archived.getvalue()
    method, path, body = docker_api.asked[0]
    assert (method, path, body) == (
        "PUT",
        f"{API}/containers/launch-x/archive?path=%2Fwork&copyUIDGID=1",
        b"tar",
    )


def test_an_archive_put_keeping_its_owners_doesnt_ask_docker_to_change_them(docker_api):
    docker_api.replies.append((200, b""))
    Docker(docker_api.path).put_archive("app-x", "/run", b"tar", keep_owners=True)
    method, path, body = docker_api.asked[0]
    assert (method, path, body) == ("PUT", f"{API}/containers/app-x/archive?path=%2Frun", b"tar")


def test_an_image_docker_lacks_is_pulled_by_its_digest(docker_api):
    docker_api.replies += [(404, b"{}"), (200, b'{"status": "pulled"}'), (200, b"{}")]
    Docker(docker_api.path).ensure_image(PINNED_IMAGE)
    assert docker_api.asked[1][:2] == (
        "POST",
        f"{API}/images/create?fromImage="
        + PINNED_IMAGE.replace("/", "%2F").replace(":", "%3A").replace("@", "%40"),
    )


def test_a_pull_that_leaves_no_image_is_couldnt_check(docker_api):
    docker_api.replies += [(404, b"{}"), (200, b'{"error": "made-up"}'), (404, b"{}")]
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).ensure_image(PINNED_IMAGE)


def test_a_status_docker_shouldnt_give_is_vendor_failed_without_its_text(docker_api):
    docker_api.replies.append((500, b'{"message": "made-up docker text"}'))
    with pytest.raises(VendorFailed) as raised:
        Docker(docker_api.path).start("launch-x")
    assert str(raised.value) == "Docker answered 500 to POST /containers/launch-x/start"


@pytest.fixture
def macos_temporary_folder(tmp_path, monkeypatch):
    """A temporary folder with a path as long as macOS gives a user."""
    folder = tmp_path / ("x" * 60)
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))


def test_the_sockets_path_fits_macos_whatever_the_temporary_folder(
    macos_temporary_folder, socket_path
):
    # macOS's sockaddr_un holds 104 bytes, the closing NUL among them.
    assert len(os.fsencode(socket_path)) + 1 <= 104


def test_no_socket_is_vendor_failed(socket_path):
    with pytest.raises(VendorFailed) as raised:
        Docker(socket_path).start("launch-x")
    assert str(raised.value) == "Docker gave no answer: FileNotFoundError"


def test_removing_what_isnt_there_is_done(docker_api):
    docker_api.replies += [(404, b"{}"), (404, b"{}")]
    docker = Docker(docker_api.path)
    docker.remove_container("launch-x")
    docker.remove_network("launch-x")
    assert [m for m, _, _ in docker_api.asked] == ["DELETE", "DELETE"]


def test_the_subnets_in_use_and_the_landlords_networks_are_listed(docker_api):
    networks = [
        {"Name": "bridge", "IPAM": {"Config": [{"Subnet": "172.17.0.0/16"}]}},
        {"Name": "launch-x", "Labels": {"sds.landlord": "launch"}, "IPAM": {"Config": None}},
    ]
    docker_api.replies += [
        (200, json.dumps(networks).encode()),
        (200, json.dumps(networks[1:]).encode()),
    ]
    docker = Docker(docker_api.path)
    assert docker.subnets() == {"172.17.0.0/16"}
    [listed] = docker.networks("sds.landlord")
    assert (listed.name, listed.labels) == ("launch-x", {"sds.landlord": "launch"})


def test_a_streamed_exec_writes_its_standard_output_and_gives_its_errors_and_exit_code(docker_api):
    docker_api.replies += [
        (201, b'{"Id": "abc123"}'),
        (200, frames((1, b"PGDMP "), (2, b"a warning\n"), (1, b"rest"))),
        (200, b'{"ExitCode": 0, "Running": false}'),
    ]
    into = io.BytesIO()
    ran = Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], into, 30, 64)
    assert ran == Executed(0, b"a warning\n", False)
    assert into.getvalue() == b"PGDMP rest"
    created = json.loads(docker_api.asked[0][2])
    assert created == {"Cmd": ["pg_dump"], "AttachStdout": True, "AttachStderr": True}
    assert [path for _, path, _ in docker_api.asked] == [
        f"{API}/containers/dbuuida1/exec",
        f"{API}/exec/abc123/start",
        f"{API}/exec/abc123/json",
    ]


def test_a_streamed_execs_errors_past_their_cap_keep_their_end_and_never_reach_the_output(
    docker_api,
):
    errors = b"e" * 10 + b"x" * ERRORS_CAP
    docker_api.replies += [
        (201, b'{"Id": "abc123"}'),
        (200, frames((1, b"PGDM"), (2, errors), (1, b"P!"))),
        (200, b'{"ExitCode": 1, "Running": false}'),
    ]
    into = io.BytesIO()
    ran = Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], into, 30, 1024)
    assert ran == Executed(1, b"x" * ERRORS_CAP, True)
    assert into.getvalue() == b"PGDMP!"


def test_a_streamed_exec_past_its_cap_stops_with_past_cap(docker_api):
    docker_api.replies += [(201, b'{"Id": "abc123"}'), (200, frames((1, b"x" * 8), (1, b"y" * 8)))]
    into = io.BytesIO()
    with pytest.raises(PastCap):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], into, 30, 12)
    assert into.getvalue() == b"x" * 8


def test_a_streamed_exec_past_its_time_limit_fails(docker_api, monkeypatch):
    docker_api.replies += [(201, b'{"Id": "abc123"}'), (200, frames((1, b"x")))]
    clock = iter([0.0, 31.0])
    monkeypatch.setattr("sds.landlord.docker.time.monotonic", lambda: next(clock))
    with pytest.raises(VendorFailed, match="time limit"):
        Docker(docker_api.path).execute_into("dbuuida1", ["pg_dump"], io.BytesIO(), 30, 12)


def test_a_launchs_or_a_probes_container_drops_every_capability(docker_api):
    docker_api.replies.append((201, b'{"Id": "abc"}'))
    new = NewContainer(PINNED_IMAGE, ("sleep", "9"), {}, "launch-x", 500, 256, "/work")
    Docker(docker_api.path).create_container("launch-x", new)
    host = json.loads(docker_api.asked[0][2])["HostConfig"]
    assert (host["CapDrop"], host["SecurityOpt"]) == (["ALL"], ["no-new-privileges"])
    assert not {"CapAdd", "Privileged"} & host.keys()


OWN_IMAGE = "images.invalid/app-made-up:" + "a" * 40
OWN_PATH = "images.invalid%2Fapp-made-up%3A" + "a" * 40


def test_an_images_id_is_read_and_none_is_given_for_one_docker_lacks(docker_api):
    docker_api.replies += [(200, b'{"Id": "sha256:made-up"}'), (404, b"{}")]
    docker = Docker(docker_api.path)
    assert (docker.image_id(OWN_IMAGE), docker.image_id(OWN_IMAGE)) == ("sha256:made-up", None)
    assert docker_api.asked[0][:2] == ("GET", f"{API}/images/{OWN_PATH}/json")


def test_an_image_with_no_id_given_is_couldnt_check(docker_api):
    docker_api.replies.append((200, b"{}"))
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).image_id(OWN_IMAGE)


@pytest.mark.parametrize(("listed", "used"), [(b'[{"Id": "x"}]', True), (b"[]", False)])
def test_an_image_is_used_by_any_container_a_stopped_one_too(docker_api, listed, used):
    docker_api.replies.append((200, listed))
    assert Docker(docker_api.path).is_image_used(OWN_IMAGE) is used
    asked = docker_api.asked[0][1]
    assert asked.startswith(f"{API}/containers/json?all=1&filters=") and "ancestor" in asked


@pytest.mark.parametrize(("used", "query"), [(True, "?force=1"), (False, "")])
def test_an_image_that_may_be_in_use_is_never_removed_by_force(docker_api, used, query):
    docker_api.replies.append((200, b"[]"))
    Docker(docker_api.path).remove_image(OWN_IMAGE, used=used)
    assert docker_api.asked[0][:2] == ("DELETE", f"{API}/images/{OWN_PATH}{query}")


@pytest.mark.parametrize(
    ("state", "health"),
    [({"Running": True, "Health": {"Status": "unhealthy"}}, "unhealthy"), ({"Running": True}, "")],
)
def test_an_inspect_gives_a_containers_health_or_nothing_when_nothing_checks_it(
    docker_api, state, health
):
    docker_api.replies.append((200, json.dumps({"Name": "/made-up", "State": state}).encode()))
    found = Docker(docker_api.path).inspect("made-up")
    assert found is not None and found.health == health
