"""The landlord's compose file for the dev run (`deploy/dev/landlord.compose.yaml`): it passes each
of the landlord's settings through by its own name and holds no value, and gives the process the
Docker socket's group, which Coolify 4.7.11 drops from Custom Docker Options (gap 7)."""

import re

from sds.landlord.settings import OPTIONAL, READERS
from tests.landlord.dev_kit.conftest import KIT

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
        name for name, _ in READERS.values()
    }
    assert {name for name, found in passed.items() if found["rule"] == ":-"} == {
        name for group in OPTIONAL for name, _ in group.values()
    }


def test_the_environment_holds_no_value():
    lines = _environment().splitlines()
    assert lines == [found.group(0) for found in PASSED.finditer(_environment())]


def test_it_joins_the_landlords_network_and_coolify_isnt_told_to_join_its_proxy():
    service, networks = COMPOSE.split("\nnetworks:\n")
    assert "    networks:\n      - sds-landlord\n" in service
    assert networks == '  sds-landlord:\n    external: "${SDS_NETWORK_IS_EXTERNAL:-true}"\n'


def test_the_process_gets_the_sockets_group_and_the_socket():
    assert '    group_add:\n      - "${SDS_DOCKER_SOCKET_GID:?}"\n' in COMPOSE
    assert "      - /var/run/docker.sock:/var/run/docker.sock\n" in COMPOSE
    assert '    image: "ghcr.io/alobarquest/sds-landlord:${SDS_LANDLORD_COMMIT:?}"\n' in COMPOSE
