"""D-161 and D-164: a launch's network is cut from the launches' range and probed before it's used,
against a port of the server's own, one Docker publishes, and a private address. A target the probe
reaches, a refusal no probe from outside the range shows to be the firewall's, or a probe
that couldn't run, removes the network and answers 503, logged; so does Docker failing at any step,
which is never a start."""

import socket
import subprocess
import sys
from ipaddress import IPv4Network

import pytest

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.launch_network import (
    CONNECTED,
    CONTROL_NETWORK,
    PROBE,
    REFUSED,
    TARGETS,
    free_subnet,
)
from tests.landlord.conftest import LAUNCH_DNS, log_lines, start_body


def nothing_left(docker):
    return docker.containers_ == {} and docker.networks_ == {}


def test_the_probe_tries_the_servers_address_and_port_from_the_new_network(landlord, docker):
    landlord.ask(START_PATH, start_body())
    [(probe, new), (control, outside), _] = docker.created
    assert probe.startswith("probe-launch-")
    assert new.image == landlord.launches.settings.probe_image
    assert new.command[:2] == ("python3", "-c")
    assert new.command[3:] == ("10.0.0.1:22", "10.0.0.1:443", "169.254.169.254:80")
    assert new.network == probe.removeprefix("probe-")
    assert (control, outside.network) == (f"control-{new.network}", CONTROL_NETWORK)
    assert outside.command == new.command
    assert probe not in docker.containers_ and control not in docker.containers_


@pytest.mark.parametrize("control_exit", [REFUSED, CONNECTED - 1, CONNECTED - 2, CONNECTED - 4])
def test_a_refusal_no_probe_from_outside_the_range_shows_is_the_firewalls_couldnt_check(
    landlord, docker, capfd, control_exit
):
    docker.control_exit = control_exit
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)
    [line] = log_lines(capfd.readouterr())
    assert "outside the reserved range" in line["reason"]


def test_a_control_that_errors_is_couldnt_check(landlord, docker):
    docker.control_exit = 1
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)


def test_a_server_the_probe_reaches_is_refused_without_the_control(landlord, docker):
    docker.probe_exit = CONNECTED
    landlord.ask(START_PATH, start_body())
    [(probe, _)] = docker.created
    assert probe.startswith("probe-")


@pytest.mark.parametrize(("bit", "reached"), [(1 << n, each) for n, each in enumerate(TARGETS)])
def test_any_one_target_the_probe_reaches_refuses_the_network(
    landlord, docker, capfd, bit, reached
):
    docker.probe_exit = REFUSED + bit
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert nothing_left(docker)
    [line] = log_lines(capfd.readouterr())
    assert line["reason"] == f"a client network reaches {reached}: a firewall rule is missing"


@pytest.mark.parametrize("exit_code", [0, 1, 2, REFUSED - 1, CONNECTED + 1, 137])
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


def test_a_launch_asks_public_dns_servers_since_it_reaches_no_private_one(landlord, docker):
    landlord.ask(START_PATH, start_body())
    [_, _, (_, launch)] = docker.created
    assert launch.dns == LAUNCH_DNS


@pytest.fixture
def ports():
    """A port on this machine that answers, and one that doesn't."""
    with socket.socket() as listening, socket.socket() as silent:
        listening.bind(("127.0.0.1", 0))
        listening.listen()
        silent.bind(("127.0.0.1", 0))
        yield listening.getsockname()[1], silent.getsockname()[1]


@pytest.mark.parametrize("answering", [(), (0,), (1,), (2,), (0, 2), (0, 1, 2)])
def test_the_probes_own_code_exits_with_which_targets_connect(ports, answering):
    live, dead = ports
    targets = [f"127.0.0.1:{live if n in answering else dead}" for n in range(len(TARGETS))]
    done = subprocess.run([sys.executable, "-I", "-c", PROBE, *targets], timeout=30)
    assert done.returncode == REFUSED + sum(1 << n for n in answering)


def test_the_probes_own_code_couldnt_check_a_target_it_cant_read():
    done = subprocess.run(
        [sys.executable, "-I", "-c", PROBE, "nowhere"], timeout=30, capture_output=True
    )
    assert not REFUSED <= done.returncode <= CONNECTED
