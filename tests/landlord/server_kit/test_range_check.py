"""The reserved address range, checked before the kit makes anything: free is passed, taken is
failed, and a server that can't be read is couldn't check. Only passed lets the run go on."""

import pytest
from kit_networks import range_check

from sds.checks.result import Answer

STEP = "reserved range"


def answer(world):
    return range_check(world.server, world.kit.settings.server["reserved_range"])


def test_a_free_range_is_passed(world):
    assert answer(world).answer is Answer.PASSED


@pytest.mark.parametrize("subnet", ["10.240.7.0/24", "10.240.0.0/12", "10.0.0.0/8"])
def test_a_range_another_docker_network_uses_is_failed_and_makes_nothing(world, subnet):
    world.server.add_network("somebody-elses", subnet)
    code, lines, changes = world.run()
    assert (code, changes) == (1, [])
    assert lines[0]["step"] == STEP and "somebody-elses" in lines[0]["reason"]


@pytest.mark.parametrize(
    "route",
    [
        "10.240.8.0/24 dev wg0 proto kernel scope link src 10.240.8.1",
        "10.0.0.0/8 via 192.0.2.7 dev eth1",
        "blackhole 10.240.0.0/16",
        "local 10.240.9.9 dev lo table local",
    ],
)
def test_a_range_a_route_of_the_servers_uses_is_failed_and_makes_nothing(world, route):
    world.server.routes += route + "\n"
    code, lines, changes = world.run()
    assert (code, changes) == (1, [])
    assert "a route" in lines[0]["reason"]


@pytest.mark.parametrize("failing", ["every_network", "ip"])
def test_a_server_that_cant_be_read_is_couldnt_check_and_makes_nothing(world, failing):
    world.server.failing.add(failing)
    code, lines, changes = world.run()
    assert (code, changes) == (3, [])
    assert (lines[0]["step"], lines[0]["answer"]) == (STEP, "couldn't check")


def test_routes_it_cant_read_are_couldnt_check(world):
    world.server.routes = "what's this\n"
    assert answer(world).answer is Answer.COULDNT_CHECK


def test_a_route_by_several_ways_is_read_by_its_range(world):
    ways = "\tnexthop via 192.0.2.1 dev eth0 weight 1\n\tnexthop via 192.0.2.2 dev eth1 weight 1\n"
    world.server.routes = "default proto static\n" + ways
    assert answer(world).answer is Answer.PASSED
    world.server.routes += "10.240.0.0/20 proto static\n" + ways
    assert answer(world).answer is Answer.FAILED


def test_sdss_own_networks_and_their_routes_dont_take_the_range(world):
    world.run()
    world.server.add_network("launch-1", "10.240.0.0/28", {"sds.landlord": "launch"})
    for network in world.server.networks_.values():
        if network.name != "coolify":
            world.server.routes += f"{network.subnets[0]} dev br-{network.id[:12]} scope link\n"
    assert answer(world).answer is Answer.PASSED
