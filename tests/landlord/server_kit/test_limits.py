"""Each SDS container has CPU and memory limits, all of them count toward the client's share of the
server (D-155), and the example keeps SDS with one test client within 2 processors and 3 GB."""

import tomllib

import pytest
from kit_derived import read_settings
from kit_settings import PARTS, total

from sds.landlord.clients import Share, read_clients
from sds.landlord.launch_network import PROBE_CPU_MILLICORES, PROBE_MEMORY_MIB
from tests.landlord.server_kit.conftest import EXAMPLE, PROXY
from tests.landlord.server_kit.test_rule_20 import refused

MOST = Share(cpu_millicores=2000, memory_mib=3 * 1024)
# The test member's app, as onboarding creates it, beside SDS's own containers.
MEMBERS_APP = Share(cpu_millicores=250, memory_mib=256)


def test_the_examples_limits_add_up_within_two_processors_and_three_gigabytes():
    settings = read_settings(EXAMPLE)
    limits = [settings.limits[part] for part in PARTS]
    launch = Share(
        settings.instance["make_launch_cpu_millicores"], settings.instance["make_launch_memory_mib"]
    )
    probe = Share(PROBE_CPU_MILLICORES, PROBE_MEMORY_MIB)
    every = [*limits, launch, MEMBERS_APP, probe]
    assert sum(each.cpu_millicores for each in every) <= MOST.cpu_millicores
    assert sum(each.memory_mib for each in every) <= MOST.memory_mib
    assert settings.share == MOST
    assert total(settings) == Share(
        sum(each.cpu_millicores for each in (*limits, launch)),
        sum(each.memory_mib for each in (*limits, launch)),
    )


def test_every_container_the_kit_makes_has_its_limits(world):
    world.run()
    limits = {(each.cpu_millicores, each.memory_mib) for each in world.kit.settings.limits.values()}
    boxes = [box for name, box in world.server.boxes.items() if name != PROXY]
    assert {(box.cpu_millicores, box.memory_mib) for box in boxes} == limits
    [migrate] = [c for c, _ in world.server.commands if c[:2] == ["docker", "run"]]
    assert "--cpus" in migrate and "--memory" in migrate


def test_every_part_counts_toward_the_clients_share_in_the_landlords_list(world, tmp_path):
    world.run()
    [landlord] = world.server.named("landlord-")
    path = tmp_path / "clients.toml"
    path.write_bytes(world.server.boxes[landlord].files["/var/lib/sds-landlord/clients.toml"][0])
    client = read_clients(path)["testclient"]
    limits = world.kit.settings.limits
    assert client.share == world.kit.settings.share
    # Change Manager's count from the landlord's own record of creating it.
    assert client.standing == {
        "sds-landlord": limits["landlord"],
        "testclient-record": limits["record"],
        "testclient-instance": limits["instance"],
    }


@pytest.mark.parametrize("which", ["cpu_millicores = 2000", "memory_mib = 3072"])
def test_a_share_the_parts_and_one_launch_dont_fit_is_refused(changed_settings, which):
    name = which.partition(" ")[0]
    assert tomllib.loads(EXAMPLE.read_text())["share"][name] == int(which.split()[-1])
    [problem] = refused(changed_settings((which, f"{name} = 1499")))
    assert problem.startswith("share:")


def test_a_standing_container_with_other_limits_is_failed_and_left(world):
    world.run()
    world.server.boxes["testclient-instance"].memory_mib = 9999
    code, lines, changes = world.run()
    assert (code, changes) == (1, [])
    assert "other limits" in lines[-2]["reason"]
