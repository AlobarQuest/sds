"""The landlord's compose file (`deploy/server/landlord.compose.yaml`): it passes each of the
landlord's settings through by its own name and holds no value, sets the container's limits, gives
it the least access it runs with, and
gives the process the Docker socket's group, which Coolify drops from Custom Docker Options."""

import re

from kit_derived import IMAGES_OWN, landlords_environment, read_settings

from sds.landlord.settings import OPTIONAL, READERS, WITH_DEFAULTS
from tests.landlord.server_kit.conftest import EXAMPLE, KIT

COMPOSE = (KIT / "landlord.compose.yaml").read_text()
# One environment line: `      NAME: "${NAME:?}"`, or `:-` for a setting that may be empty.
PASSED = re.compile(
    r'^ {6}(?P<name>[A-Z0-9_]+): "\$\{(?P<given>[A-Z0-9_]+)(?P<rule>:\?|:-)\}"$', re.M
)


def _environment():
    return COMPOSE.split("    environment:\n")[1].split("\nvolumes:")[0]


def test_each_landlord_setting_is_passed_through_by_its_own_name():
    passed = {found["name"]: found for found in PASSED.finditer(_environment())}
    assert all(found["name"] == found["given"] for found in passed.values())
    assert {name for name, found in passed.items() if found["rule"] == ":?"} == {
        name for name, _ in READERS.values() if name != IMAGES_OWN
    }
    assert {name for name, found in passed.items() if found["rule"] == ":-"} == {
        name for group in OPTIONAL for name, _ in group.values()
    } | {name for name, _, _ in WITH_DEFAULTS.values()}


def test_the_environment_holds_no_value():
    lines = _environment().splitlines()
    assert lines == [found.group(0) for found in PASSED.finditer(_environment())]


def test_the_kit_gives_every_setting_the_file_passes_through():
    passed = {found["name"] for found in PASSED.finditer(_environment())}
    assert passed == set(landlords_environment(read_settings(EXAMPLE)))


def test_it_names_no_network_so_coolify_joins_its_proxy_to_none():
    assert not re.search(r"^\s*(networks|external|ports):", COMPOSE, re.M)


def test_the_process_gets_the_sockets_group_and_the_socket():
    assert '    group_add:\n      - "${SDS_DOCKER_SOCKET_GID:?}"\n' in COMPOSE
    assert "      - /var/run/docker.sock:/var/run/docker.sock\n" in COMPOSE


def test_its_image_and_limits_are_the_settings():
    image = "${SDS_LANDLORD_IMAGE_NAME:?}@sha256:${SDS_LANDLORD_IMAGE_SHA256:?}"
    assert f'    image: "{image}"\n' in COMPOSE
    assert '    cpus: "${SDS_LANDLORD_CPUS:?}"\n' in COMPOSE
    assert '    mem_limit: "${SDS_LANDLORD_MEMORY:?}"\n' in COMPOSE


def test_it_has_a_read_only_root_file_system_no_capability_and_no_way_to_gain_one():
    assert "    read_only: true\n" in COMPOSE
    assert "    cap_drop:\n      - ALL\n" in COMPOSE
    assert "    security_opt:\n      - no-new-privileges:true\n" in COMPOSE
    assert not re.search(r"^\s*(privileged|cap_add|pid|ipc|devices|userns_mode):", COMPOSE, re.M)


def test_what_is_written_there_goes_to_its_two_named_volumes():
    """Its state, and the files placed in it: Docker puts no file in a read-only container but on a
    volume."""
    [volumes] = re.findall(r"^    volumes:\n((?:      - .+\n)+)", COMPOSE, re.M)
    mounts = dict(line.strip("- \n").split(":", 1) for line in volumes.splitlines())
    mounts.pop("/var/run/docker.sock")
    assert mounts == {
        "sds-landlord-state": "/var/lib/sds-landlord",
        "sds-landlord-placed": "/run/sds",
    }
    assert COMPOSE.endswith("\nvolumes:\n  sds-landlord-state:\n  sds-landlord-placed:\n")
    written = [value for value in landlords_environment(read_settings(EXAMPLE)).values()]
    under = [value for value in written if value.startswith("/") and "docker.sock" not in value]
    assert under and all(value.startswith(tuple(mounts.values())) for value in under)
