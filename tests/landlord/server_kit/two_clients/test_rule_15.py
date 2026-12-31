"""Rule 15: one repeatable process creates an instance, a second client's on the same server too.
Whichever client is first, each run makes its own client's instance from that client's settings
file alone and leaves the other's as it was, and a run again for either changes nothing for
either."""

import copy
import tomllib

import pytest
from kit import A_PERSONS_STEP, STEPS
from kit_derived import Names, read_settings
from kit_networks import BOOT_SERVICE
from kit_timer import SERVICE

from tests.landlord.server_kit.conftest import CLIENTS_FILE

NAMES = [name for name, _ in STEPS]
LANDLORD_NETWORKS = {"sds-testclient-landlord", "sds-secondclient-landlord"}
ORDERS = pytest.mark.parametrize("first", ["testclient", "secondclient"])


def ran(world):
    """The steps that changed something and what they changed, by a run that passes."""
    code, lines, changes = world.run()
    assert code == 0, lines[-2:]
    return lines[-1]["changed"], changes


def its_own(world):
    """All that's one client's own: its containers, whole, its networks, its part of the landlord's
    list, each file the landlord holds for it alone, and what the server keeps in its folder."""
    server, names = world.server, Names(world.kit.settings.name)
    resources = (names.instance, names.change_manager, names.record)
    uuids = [uuid for each in resources for uuid in world.held(each)]
    ours = {name for name in server.boxes if name.partition("-")[0] in uuids}
    [landlord] = server.named("landlord-")
    held = server.boxes[landlord].files
    parts = tomllib.loads(held[CLIENTS_FILE][0].decode())["clients"]
    folder = world.kit.root / "opt/sds" / names.client
    return copy.deepcopy(
        {
            "containers": {n: vars(server.boxes[n]) for n in sorted({names.instance, *ours})},
            "networks": {n: v for n, v in server.networks_.items() if names.project in n},
            "listed": parts.get(names.client),
            "held": {path: file for path, file in held.items() if names.client in path},
            "kept": {path.name: path.read_bytes() for path in folder.iterdir()},
        }
    )


def in_order(empty, first):
    return tuple(empty) if first == "testclient" else tuple(empty)[::-1]


@ORDERS
def test_rule_15_one_server_takes_both_clients_in_either_order(empty, first):
    one, other = in_order(empty, first)
    ran(one)
    before, landlord = its_own(one), empty.landlord.id
    changed, changes = ran(other)

    assert its_own(one) == before
    assert not any(one.kit.settings.name in each for each in changes)
    # The landlord is the same one, never started again, with a place on both landlord networks.
    assert empty.landlord.id == landlord and "landlord" not in changed
    assert empty.landlord.networks >= LANDLORD_NETWORKS
    # The proxy, the landlord, and three of each client's.
    assert len(empty.server.boxes) == 2 + 2 * 3
    listed = tomllib.loads(empty.landlord.files[CLIENTS_FILE][0].decode())["clients"]
    assert listed.keys() == {"testclient", "secondclient"}

    for world in (one, other, one):
        assert ran(world) == ([], [])


@ORDERS
def test_rule_15_each_clients_apps_keep_their_firewall_rules_whoever_runs(empty, first):
    one, other = in_order(empty, first)
    for world in (one, other, one):
        ran(world)
    subnets = {str(world.kit.settings.server["apps_subnet"]) for world in empty}
    assert subnets <= set(empty.server.rules_for)
    # After the server restarts, too.
    service = (one.kit.root / "etc/systemd/system" / BOOT_SERVICE).read_text()
    assert " ".join(empty.server.rules_for) in service


@pytest.mark.parametrize(
    ("failing", "at"),
    [
        ("firewall", "firewall"),
        ("migrate", "record's migrations"),
        ("issue credential", "instance's files"),
        ("ask", "Change Manager"),
    ],
)
def test_rule_15_a_second_client_stopped_partway_leaves_the_first_and_goes_on_from_there(
    empty, failing, at
):
    ran(empty.first)
    before = its_own(empty.first)
    empty.server.failing.add(failing)
    code, lines, _ = empty.second.run()
    assert code in (1, 3) and lines[-1]["at"] == at
    empty.server.failing.clear()
    assert its_own(empty.first) == before
    # The first's own run is held up by nothing of the second's.
    ran(empty.first)
    assert its_own(empty.first) == before

    changed, _ = ran(empty.second)
    assert not set(changed) & set(NAMES[: NAMES.index(at)]) - {"firewall"}
    assert its_own(empty.first) == before
    assert [ran(world) for world in empty] == [([], []), ([], [])]


def test_rule_15_a_second_client_waits_for_a_persons_step_and_goes_on_from_it(empty):
    ran(empty.first)
    destinations = empty.second.coolify.destinations
    added = {name: destinations.pop(name) for name in list(destinations) if "secondclient" in name}
    code, lines, _ = empty.second.run()
    assert (code, lines[-1]["at"]) == (A_PERSONS_STEP, "place in Coolify")
    assert "sds-secondclient-apps" in lines[-2]["reason"]
    ran(empty.first)
    destinations |= added
    ran(empty.second)
    assert [ran(world) for world in empty] == [([], []), ([], [])]


def test_rule_15_a_new_landlord_joins_every_clients_network_whoever_runs(clients):
    for world in clients:
        path = world.kit.settings.file
        path.write_text(path.read_text().replace('LOGS_LINES = "1000"', 'LOGS_LINES = "2000"'))
        world.kit.settings = read_settings(path)
    before = clients.landlord.id
    assert "landlord" in ran(clients.first)[0]
    assert clients.landlord.id != before
    assert clients.landlord.networks >= LANDLORD_NETWORKS
    assert ran(clients.second) == ([], [])


def test_rule_15_a_client_whose_own_settings_change_leaves_the_others_part(clients):
    first, second = clients
    before = its_own(first)
    path = second.kit.settings.file
    path.write_text(path.read_text().replace("cpu_millicores = 2000", "cpu_millicores = 2500"))
    second.kit.settings = read_settings(path)
    assert ran(second)[0] == ["landlord's list"]
    assert its_own(first) == before
    assert ran(first) == ([], [])


def test_rule_15_the_timers_service_gives_each_client_its_time(clients):
    service = clients.first.kit.root / "etc/systemd/system" / SERVICE
    assert "TimeoutStartSec=300\n" in service.read_text()
