"""The shared proxy's fixed address on each client's two networks: the landlord puts a replaced
proxy back there by itself, and no other container is ever given that address."""

import json
from ipaddress import IPv4Address, IPv4Network

import pytest

from sds.landlord.client_list import ClientList
from sds.landlord.clients import ListError
from sds.landlord.docker import API, Docker
from sds.landlord.proxy_networks import hold_everywhere, others_range, proxys_address
from sds.landlord.vendors import VendorFailed
from tests.fakes.docker.conftest import FakeProxy
from tests.landlord.conftest import PROXY, log_lines
from tests.landlord.creates.conftest import SUBNETS

FIXED = {name: IPv4Address(subnet.replace(".0/24", ".254")) for name, subnet in SUBNETS.items()}


@pytest.fixture
def docker(creating):
    docker = creating.launches.docker
    docker.others[PROXY] = FakeProxy({"coolify": IPv4Address("10.0.1.9")})
    return docker


def hold(creating):
    path, journal = creating.paths["clients"], creating.launches.journal
    clients = ClientList(path, path.parent / "state", journal, ())
    hold_everywhere(creating.launches.docker, PROXY, clients)


def test_a_replaced_proxy_joins_every_clients_networks_again_at_its_address(creating, docker):
    hold(creating)
    assert docker.others[PROXY].addresses == {"coolify": IPv4Address("10.0.1.9")} | FIXED
    docker.moved.clear()
    hold(creating)
    assert docker.moved == []


def test_a_proxy_at_an_address_docker_picked_is_moved_to_its_own(creating, docker):
    docker.others[PROXY].addresses = FIXED | {"client-a-apps": IPv4Address("10.240.250.2")}
    hold(creating)
    assert docker.others[PROXY].addresses == FIXED
    assert docker.moved == [
        ("disconnect", PROXY, "client-a-apps"),
        ("connect", PROXY, "client-a-apps"),
    ]


def test_a_proxy_someone_else_puts_back_at_the_same_moment_is_in_place(creating, docker, capfd):
    connect = docker.connect

    def beaten(name, network, address):
        connect(name, network, address)
        raise VendorFailed("Docker answered 403 to POST /networks/connect")

    docker.connect = beaten
    hold(creating)
    assert docker.others[PROXY].addresses.items() >= FIXED.items()
    assert not any("reason" in each for each in log_lines(capfd.readouterr()))


def test_one_network_that_isnt_there_is_logged_and_the_rest_go_on(creating, docker, capfd):
    del docker.networks_["client-a-apps"]
    hold(creating)
    assert set(docker.others[PROXY].addresses) == {"coolify", *FIXED} - {"client-a-apps"}
    [line] = [each for each in log_lines(capfd.readouterr()) if "reason" in each]
    assert line["name"] == "client-a-apps"


@pytest.mark.parametrize("there", [True, False])
def test_a_proxy_that_isnt_running_is_logged_and_nothing_is_moved(creating, docker, capfd, there):
    docker.others[PROXY].running = False
    if not there:
        del docker.others[PROXY]
    hold(creating)
    assert docker.moved == []
    assert {each["reason"] for each in log_lines(capfd.readouterr())} == {"the proxy isn't running"}


def test_a_list_that_cant_be_read_moves_nothing(creating, docker):
    creating.paths["clients"].write_text("not a list")
    with pytest.raises(ListError):
        hold(creating)
    assert docker.moved == []


@pytest.mark.parametrize("subnet", ["10.240.250.0/24", "10.240.250.16/28"])
def test_no_other_container_is_given_the_proxys_address(subnet):
    network = IPv4Network(subnet)
    assert proxys_address(network) in network
    assert proxys_address(network) not in others_range(network)
    assert network.network_address + 1 in others_range(network)


def test_docker_is_asked_for_the_address_and_gives_the_subnet(docker_api):
    subnet = {"IPAM": {"Config": [{"Subnet": "10.240.250.0/24"}]}}
    docker_api.replies = [(200, b""), (200, json.dumps(subnet).encode())]
    docker = Docker(docker_api.path)
    docker.connect(PROXY, "client-a-apps", IPv4Address("10.240.250.254"))
    assert docker.subnet_of("client-a-apps") == IPv4Network("10.240.250.0/24")
    method, path, sent = docker_api.asked[0]
    assert (method, path) == ("POST", f"{API}/networks/client-a-apps/connect")
    assert json.loads(sent) == {
        "Container": PROXY,
        "EndpointConfig": {"IPAMConfig": {"IPv4Address": "10.240.250.254"}},
    }


@pytest.mark.parametrize("config", [None, [], [{}], [{"Subnet": "fd00::/64"}], [{"Subnet": 1}]])
def test_a_network_with_no_one_ipv4_subnet_raises(docker_api, config):
    docker_api.replies = [(200, json.dumps({"IPAM": {"Config": config}}).encode())]
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).subnet_of("client-a-apps")
