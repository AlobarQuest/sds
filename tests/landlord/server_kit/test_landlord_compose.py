"""The landlord's compose file (`deploy/server/landlord.compose.yaml`): it passes each of the
landlord's settings through by its own name and holds no value, sets the container's limits, and
gives the process the Docker socket's group, which Coolify drops from Custom Docker Options."""

import re

from kit_derived import IMAGES_OWN, landlords_environment, read_settings

from sds.landlord.settings import OPTIONAL, READERS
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
    }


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
    assert '    image: "${SDS_LANDLORD_IMAGE:?}"\n' in COMPOSE
    assert '    cpus: "${SDS_LANDLORD_CPUS:?}"\n' in COMPOSE
    assert '    mem_limit: "${SDS_LANDLORD_MEMORY:?}"\n' in COMPOSE
