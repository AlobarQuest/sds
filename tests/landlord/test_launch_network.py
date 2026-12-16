"""D-161: a launch's network is cut from the reserved range and probed before it's used. A server
the probe reaches, or a probe that couldn't run, removes the network and answers 503, logged; so
does Docker failing at any step, which is never a start."""

from ipaddress import IPv4Network

import pytest

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.launch_network import CONNECTED, free_subnet
from tests.landlord.conftest import log_lines, start_body


def nothing_left(docker):
    return docker.containers_ == {} and docker.networks_ == {}


def test_the_probe_tries_the_servers_address_and_port_from_the_new_network(landlord, docker):
    landlord.ask(START_PATH, start_body())
    [(probe, new), _] = docker.created
    assert probe.startswith("probe-launch-")
    assert new.image == landlord.launches.settings.probe_image
    assert new.command[:2] == ("python3", "-c")
    assert new.command[3:5] == ("10.0.0.1", "443")
    assert new.network == probe.removeprefix("probe-")
    assert probe not in docker.containers_


def test_a_server_the_probe_reaches_refuses_the_network(landlord, docker, capfd):
    docker.probe_exit = CONNECTED
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)
    [line] = log_lines(capfd.readouterr())
    assert "firewall rule is missing" in line["reason"]


@pytest.mark.parametrize("exit_code", [0, 1, 2, 137])
def test_a_probe_that_couldnt_check_refuses_the_network(landlord, docker, exit_code):
    docker.probe_exit = exit_code
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)


@pytest.mark.parametrize(
    "failing",
    ["ensure_image", "create_network", "create_container", "wait", "put_archive", "start"],
)
def test_docker_failing_at_any_step_is_couldnt_check_and_leaves_nothing(landlord, docker, failing):
    docker.failing = {failing}
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)
    docker.failing = set()
    assert landlord.ask(START_PATH, start_body())[0] == 200


def test_the_member_code_failing_is_couldnt_check_and_starts_nothing(landlord, docker):
    landlord.launches.code.failing = True
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)


def test_a_subnet_is_one_no_network_uses():
    reserved = IPv4Network("10.240.0.0/26")
    in_use = frozenset({"10.240.0.0/28", "10.240.0.32/27", "172.17.0.0/16"})
    assert free_subnet(reserved, in_use) == "10.240.0.16/28"
    assert free_subnet(reserved, in_use | {"10.240.0.16/28"}) is None


def test_a_range_with_no_subnet_free_refuses_the_start(landlord, docker):
    docker.networks_["taken"] = ("10.240.0.0/16", {})
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert list(docker.networks_) == ["taken"]
