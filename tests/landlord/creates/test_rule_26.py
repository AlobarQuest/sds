"""Rule 26, the proxy's part: a client's landlord network is for the landlord and that client's
instance alone, so the landlord takes the shared proxy off it. It touches no other container and no
other network, and leaves one alone when it isn't sure whose it is."""

from ipaddress import IPv4Address

import pytest

from sds.checks.result import Answer
from sds.landlord.network_labels import CLIENT_LABEL, LANDLORDS, PURPOSE_LABEL
from sds.landlord.vendors import Container, VendorFailed
from tests.fakes.docker.conftest import FakeProxy
from tests.landlord.conftest import LANDLORD_NETWORKS, PROXY, add_landlord_networks, log_lines

A, B = LANDLORD_NETWORKS
ELSEWHERE = {"coolify": IPv4Address("10.0.1.9"), "client-a-apps": IPv4Address("10.240.250.254")}
ON_IT = IPv4Address("10.240.249.4")


@pytest.fixture
def docker(creating):
    docker = creating.launches.docker
    add_landlord_networks(docker)
    docker.others[PROXY] = FakeProxy(ELSEWHERE | dict.fromkeys(LANDLORD_NETWORKS, ON_IT))
    return docker


@pytest.fixture
def proxy_off(creating):
    return creating.served.proxy_off


def test_rule_26_the_proxy_is_taken_off_every_clients_landlord_network_in_one_pass(
    docker, proxy_off
):
    for at, name in enumerate(("made-up-landlord", "made-up-instance")):
        docker.hosted[str(at)] = Container(name, {}, (A, B), running=True, id=str(at))
    proxy_off.take_off()
    assert docker.others[PROXY].addresses == ELSEWHERE
    assert docker.moved == [("disconnect", PROXY, A), ("disconnect", PROXY, B)]
    assert proxy_off.look().answer is Answer.PASSED
    docker.moved.clear()
    proxy_off.take_off()
    assert docker.moved == []


OURS = {CLIENT_LABEL: "client-a", PURPOSE_LABEL: LANDLORDS}


@pytest.mark.parametrize(
    "labels",
    [
        {},
        {PURPOSE_LABEL: LANDLORDS},
        {CLIENT_LABEL: "client-a"},
        OURS | {PURPOSE_LABEL: "instance"},
        OURS | {CLIENT_LABEL: "client-c"},
    ],
)
def test_rule_26_a_network_not_surely_a_listed_clients_is_left_alone(docker, proxy_off, labels):
    docker.networks_[A] = (docker.networks_[A][0], labels)
    proxy_off.take_off()
    assert docker.moved == [("disconnect", PROXY, B)]
    assert proxy_off.look().answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("second", ["made-up-second", "client-a-apps"])
def test_rule_26_of_two_networks_labelled_as_one_clients_neither_is_touched(
    docker, proxy_off, second
):
    docker.networks_[second] = ("10.240.250.0/24", OURS)
    proxy_off.take_off()
    assert docker.moved == [("disconnect", PROXY, B)]
    found = proxy_off.look()
    assert found.answer is Answer.COULDNT_CHECK
    assert "client-a" in found.reason


def test_rule_26_a_network_the_list_gives_for_the_apps_is_never_left_by_its_labels(
    docker, proxy_off
):
    del docker.networks_[A]
    docker.networks_["client-a-apps"] = ("10.240.250.0/24", OURS)
    proxy_off.take_off()
    assert docker.moved == [("disconnect", PROXY, B)]
    assert proxy_off.look().answer is Answer.COULDNT_CHECK


def test_rule_26_one_network_that_fails_is_named_and_the_next_is_still_done(
    docker, proxy_off, capfd
):
    disconnect = docker.disconnect

    def fails(name, network):
        if network == A:
            raise VendorFailed("Docker answered 500 to POST /networks/disconnect")
        disconnect(name, network)

    docker.disconnect = fails
    proxy_off.take_off()
    assert docker.others[PROXY].addresses.keys() == {*ELSEWHERE, A}
    found = proxy_off.look()
    assert found.answer is Answer.FAILED
    assert A in found.reason and B not in found.reason
    assert A in [each.get("name") for each in log_lines(capfd.readouterr()) if "reason" in each]
    docker.disconnect = disconnect
    proxy_off.take_off()
    assert proxy_off.look().answer is Answer.PASSED
