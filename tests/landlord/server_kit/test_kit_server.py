"""The kit's own Docker calls, over a Unix socket that answers as Docker's Engine API does."""

import io
import json
import tarfile

import pytest
from kit_server import Details, Network, Ran, Server

from sds.landlord.vendors import VendorFailed

MIB = 1024 * 1024


def body(value):
    return json.dumps(value).encode()


@pytest.fixture
def server(docker_api):
    return Server(docker_api.path)


def archived(name, data, uid=10001, gid=999):
    held = io.BytesIO()
    with tarfile.open(fileobj=held, mode="w") as tar:
        entry = tarfile.TarInfo(name)
        entry.size, entry.uid, entry.gid = len(data), uid, gid
        tar.addfile(entry, io.BytesIO(data))
    return held.getvalue()


NETWORK = {
    "Name": "made-up",
    "Id": "ab" * 32,
    "Labels": None,
    "Internal": True,
    "IPAM": {"Config": [{"Subnet": "10.240.1.0/24", "Gateway": "10.240.1.1"}]},
}
CONTAINER = {
    "Name": "/made-up",
    "Id": "cd" * 32,
    "Config": {"Image": "made@sha256:up", "Env": ["A=b=c", "EMPTY="]},
    "HostConfig": {"NanoCpus": 250_000_000, "Memory": 384 * MIB, "ExtraHosts": None},
    "NetworkSettings": {"Networks": {"one": {}, "two": {}}},
    "State": {"Running": True},
    "Mounts": [
        {"Type": "volume", "Name": "x", "Source": "/var/lib/docker/x", "Destination": "/kept"},
        {"Type": "bind", "Source": "/etc", "Destination": "/host"},
    ],
}


def test_networks_are_read_with_their_subnets_and_ways_out(docker_api, server):
    host = {"Name": "host", "Id": "cd" * 32, "Labels": {}, "IPAM": {"Config": None}}
    docker_api.replies = [(200, body([NETWORK, host]))]
    assert server.every_network() == [
        Network("made-up", "ab" * 32, {}, ("10.240.1.0/24",), True),
        Network("host", "cd" * 32, {}, (), False),
    ]


@pytest.mark.parametrize("given", [{}, [{"Name": "made-up"}], ["made-up"], None])
def test_a_list_of_networks_of_another_shape_raises(docker_api, server, given):
    docker_api.replies = [(200, body(given))]
    with pytest.raises(VendorFailed):
        server.every_network()


def test_a_network_is_made_as_asked(docker_api, server):
    docker_api.replies = [(201, body({"Id": "ab"}))]
    server.make_network("made-up", "10.240.1.0/24", {"a": "b"}, internal=True)
    [(method, path, sent)] = docker_api.asked
    assert (method, path.endswith("/networks/create")) == ("POST", True)
    assert json.loads(sent) == {
        "Name": "made-up",
        "Driver": "bridge",
        "Internal": True,
        "EnableIPv6": False,
        "Labels": {"a": "b"},
        "IPAM": {"Config": [{"Subnet": "10.240.1.0/24"}]},
    }


def test_a_network_that_keeps_addresses_back_is_made_and_read_with_its_range(docker_api, server):
    config = {"Subnet": "10.240.1.0/24", "IPRange": "10.240.1.0/25"}
    docker_api.replies = [
        (201, body({"Id": "ab"})),
        (200, body([NETWORK | {"IPAM": {"Config": [config]}}])),
    ]
    server.make_network("made-up", "10.240.1.0/24", {}, internal=False, others="10.240.1.0/25")
    assert json.loads(docker_api.asked[0][2])["IPAM"] == {"Config": [config]}
    assert server.every_network()[0].ranges == ("10.240.1.0/25",)


def test_a_networks_members_are_their_containers_names(docker_api, server):
    docker_api.replies = [
        (200, body({"Containers": {"1": {"Name": "one"}, "2": {"Name": "two"}}})),
        (200, body({"Containers": None})),
    ]
    assert server.members("made-up") == {"one", "two"}
    assert server.members("made-up") == frozenset()


@pytest.mark.parametrize("given", [{"Containers": []}, {"Containers": {"1": {}}}])
def test_members_of_another_shape_raise(docker_api, server, given):
    docker_api.replies = [(200, body(given))]
    with pytest.raises(VendorFailed):
        server.members("made-up")


def test_a_container_is_connected_and_restarted(docker_api, server):
    docker_api.replies = [(200, b""), (204, b"")]
    server.connect("one", "made-up")
    server.restart("one")
    (_, joined, sent), (_, restarted, _) = docker_api.asked
    assert joined.endswith("/networks/made-up/connect") and json.loads(sent) == {"Container": "one"}
    assert restarted.endswith("/containers/one/restart")


def test_containers_are_found_by_the_start_of_their_name_alone(docker_api, server):
    listed = [{"Names": ["/app-2"]}, {"Names": ["/an-app-1"]}, {"Names": ["/app-1"]}]
    docker_api.replies = [(200, body(listed))]
    assert server.named("app-") == ["app-1", "app-2"]


def test_a_containers_details_are_what_it_runs_as(docker_api, server):
    docker_api.replies = [(200, body(CONTAINER)), (404, b"{}")]
    assert server.details("made-up") == Details(
        "made-up",
        "cd" * 32,
        "made@sha256:up",
        250,
        384,
        {"A": "b=c", "EMPTY": ""},
        frozenset(),
        frozenset({"one", "two"}),
        True,
        False,
        frozenset({("volume", "/kept"), ("/etc", "/host")}),
    )
    assert server.details("gone") is None


@pytest.mark.parametrize("without", [{"HostConfig": {}}, {"Id": None}])
def test_details_with_no_limits_or_no_id_raise(docker_api, server, without):
    docker_api.replies = [(200, body(CONTAINER | without))]
    with pytest.raises(VendorFailed):
        server.details("made-up")


def test_a_file_is_written_with_its_mode_and_owner(docker_api, server):
    docker_api.replies = [(200, b"")]
    server.write_file("made-up", "/run/sds", "token", b"held", 0o400, (10001, 999))
    [(method, path, sent)] = docker_api.asked
    assert method == "PUT" and "path=%2Frun%2Fsds" in path
    with tarfile.open(fileobj=io.BytesIO(sent)) as tar:
        [entry] = tar.getmembers()
        assert (entry.name, entry.mode, entry.uid, entry.gid) == ("token", 0o400, 10001, 999)
        held = tar.extractfile(entry)
        assert held is not None and held.read() == b"held"


def test_a_folders_owner_is_read_from_its_archive(docker_api, server):
    docker_api.replies = [(200, archived("sds", b""))]
    assert server.owner("made-up", "/run/sds") == (10001, 999)


def test_a_command_gives_its_exit_code_and_output(server):
    assert server.run(["sh", "-c", "cat; exit 3"], "given") == Ran(3, "given")
    assert server.run(["cat"]) == Ran(0, "")


def test_a_container_that_keeps_failing_at_its_start_isnt_running(docker_api, server):
    state = {"State": {"Running": True, "Restarting": True}}
    docker_api.replies = [(200, body(CONTAINER | state))]
    assert server.details("made-up").running is False


LEAST = {"ReadonlyRootfs": True, "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges:true"]}


@pytest.mark.parametrize(
    ("changed", "least"),
    [
        ({}, True),
        ({"ReadonlyRootfs": False}, False),
        ({"CapDrop": None}, False),
        ({"CapAdd": ["SYS_ADMIN"]}, False),
        ({"SecurityOpt": ["seccomp=unconfined"]}, False),
        ({"SecurityOpt": None}, False),
        ({"SecurityOpt": ["no-new-privileges", "seccomp=unconfined"]}, False),
        ({"SecurityOpt": ["no-new-privileges"]}, True),
        ({"Privileged": True}, False),
    ],
)
def test_a_container_has_the_least_access_only_when_every_part_of_it_says_so(
    docker_api, server, changed, least
):
    host = CONTAINER["HostConfig"] | LEAST | changed
    docker_api.replies = [(200, body(CONTAINER | {"HostConfig": host}))]
    assert server.details("made-up").least_access is least
