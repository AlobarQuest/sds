"""Rule 26: the landlord's container has only the access it runs with. And, with rules 18 and 19's
part in the kit: each client has a landlord network of its own, which the landlord and that client's
instance alone are on, so no network holds two clients' instances. Until both have joined, the check
couldn't check."""

import json

import pytest
from kit import check
from kit_derived import Names
from kit_networks import join, members_check, networks

from sds.checks.result import Answer
from tests.landlord.server_kit.conftest import Box, world_for

LANDLORD = "landlord-made1"


def client(name, tmp_path, capsys, changed_settings, server, subnets):
    """A made-up client's kit on the one server, its networks made."""
    path = changed_settings(
        ('name = "testclient"', f'name = "{name}"'),
        *((f"10.240.{old}.0/24", f"10.240.{new}.0/24") for old, new in subnets.items()),
    )
    kit = world_for(tmp_path, capsys, path, server).fresh()
    networks(kit)
    return kit


@pytest.fixture
def two(tmp_path, capsys, changed_settings, world):
    """Two clients on one server, each with its instance, and the one landlord on both networks."""
    server = world.server
    kits = [
        client("client-a", tmp_path, capsys, changed_settings, server, {}),
        client(
            "client-b", tmp_path, capsys, changed_settings, server, {250: 240, 251: 241, 249: 239}
        ),
    ]
    server.boxes[LANDLORD] = Box(kits[0].settings.images["landlord"], 1, 1, {"own"})
    for kit in kits:
        names = kit.names
        image = kit.settings.images["instance"]
        server.boxes[names.instance] = Box(image, 1, 1, {names.instance_network})
        for container in (LANDLORD, names.instance):
            join(server, container, names.landlord_network)
    return server, kits


def test_rule_26_no_network_holds_two_clients_instances(two):
    server, kits = two
    instances = {kit.names.instance for kit in kits}
    assert instances == {"client-a-instance", "client-b-instance"}
    assert len(server.networks_) == 7
    for network in server.networks_:
        assert len(server.members(network) & instances) <= 1
    for kit in kits:
        assert server.members(kit.names.landlord_network) == {LANDLORD, kit.names.instance}
        assert members_check(server, kit.settings, LANDLORD).answer is Answer.PASSED


def test_rule_26_another_clients_instance_on_the_network_is_failed(two):
    server, (a, b) = two
    server.boxes[b.names.instance].networks.add(a.names.landlord_network)
    for kit in (a, b):
        assert members_check(server, kit.settings, LANDLORD).answer is Answer.FAILED


def test_rule_26_the_proxy_on_the_network_is_failed_and_says_what_to_do(two):
    server, (a, b) = two
    server.boxes[a.settings.server["proxy"]].networks.add(a.names.landlord_network)
    found = members_check(server, a.settings, LANDLORD)
    assert found.answer is Answer.FAILED
    assert "wait a minute" in found.reason
    assert members_check(server, b.settings, LANDLORD).answer is Answer.PASSED
    server.boxes["stranger"] = Box("x", 1, 1, {a.names.landlord_network})
    found = members_check(server, a.settings, LANDLORD)
    assert found.answer is Answer.FAILED
    assert "wait a minute" not in found.reason


@pytest.mark.parametrize("missing", [LANDLORD, "client-a-instance"])
def test_rule_26_until_both_have_joined_it_couldnt_check(two, missing):
    server, (a, _) = two
    server.boxes[missing].networks.discard(a.names.landlord_network)
    found = members_check(server, a.settings, LANDLORD)
    assert found.answer is Answer.COULDNT_CHECK
    assert missing in found.reason


@pytest.mark.parametrize("network", ["sds-client-a-apps", "sds-client-b-instance", "coolify"])
def test_rule_26_an_instance_on_any_other_network_is_failed(two, network):
    server, (a, _) = two
    server.boxes[a.names.instance].networks.add(network)
    assert members_check(server, a.settings, LANDLORD).answer is Answer.FAILED


def test_rule_26_a_container_of_another_image_under_either_name_is_failed(two):
    server, (a, _) = two
    server.boxes[a.names.instance].image = "registry.example.test/other@sha256:" + "9" * 64
    assert members_check(server, a.settings, LANDLORD).answer is Answer.FAILED


def test_rule_26_the_landlords_network_has_no_way_out_and_no_proxy(world):
    world.run()
    names = Names("testclient")
    internal = {each.name: each.internal for each in world.server.networks_.values()}
    assert internal[names.landlord_network] is True
    assert internal[names.apps_network] is internal[names.instance_network] is False
    assert "coolify-proxy" not in world.server.members(names.landlord_network)


@pytest.mark.parametrize("subnet, internal", [("10.240.77.0/24", True), ("10.240.249.0/24", False)])
def test_rule_26_a_network_in_place_in_another_shape_is_failed_and_left(world, subnet, internal):
    labels = {"sds.network": "landlord"}
    world.server.add_network("sds-testclient-landlord", subnet, labels, internal)
    code, lines, _ = world.run()
    assert (code, lines[-2]["step"]) == (1, "networks")
    assert world.server.networks_["sds-testclient-landlord"].subnets == (subnet,)


def test_rule_26_the_check_alone_changes_nothing_and_gives_each_answer(world, capsys):
    # The put-back timer isn't there yet, which is failed.
    assert check(world.fresh()) == 1
    world.run()
    world.put_back()
    world.server.changes.clear()
    capsys.readouterr()
    assert check(world.fresh()) == 0
    world.server.boxes["testclient-instance"].networks.discard("sds-testclient-landlord")
    assert check(world.fresh()) == 3
    world.server.boxes["stranger"] = Box("x", 1, 1, {"sds-testclient-landlord"})
    assert check(world.fresh()) == 1
    assert world.server.changes == []
    last = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert last == {"run": "done", "answer": "failed", "changed": []}


def test_rule_26_a_landlord_whose_container_has_more_access_is_failed_before_a_secret_is_placed(
    world,
):
    world.coolify.keeps_the_least_access = False
    for _ in range(2):
        code, lines, _ = world.run()
        assert (code, lines[-1]["at"]) == (1, "landlord")
        assert "access" in lines[-2]["reason"]
    [landlord] = world.server.named("landlord-")
    assert world.server.boxes[landlord].files.keys() == world.server.persons_files.keys()


def test_rule_26_a_landlord_with_a_mount_its_file_doesnt_give_is_failed_before_a_secret_is_placed(
    world,
):
    world.coolify.mounts_besides = {("/etc", "/host")}
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "landlord")
    assert "access" in lines[-2]["reason"]
    [landlord] = world.server.named("landlord-")
    assert world.server.boxes[landlord].files.keys() == world.server.persons_files.keys()
