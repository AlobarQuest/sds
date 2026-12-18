"""Rule 32 for the record's port and Change Manager's container: each setting narrows the code's
range and never widens it."""

import pytest

from sds.instance.outside_settings import CHANGE_MANAGER_CONTAINER, RECORD_PORT


@pytest.mark.parametrize("port", ["0", "65536", "-1"])
def test_rule_32_a_port_outside_the_codes_range_refuses(refused, port):
    (problem,) = refused(**{RECORD_PORT.name: port})
    assert problem.startswith(f"{RECORD_PORT.name}: it's outside what the code allows")


def test_rule_32_a_container_name_longer_than_the_landlords_refuses(refused):
    (problem,) = refused(**{CHANGE_MANAGER_CONTAINER.name: f'"{"c" * 64}"'})
    assert problem.startswith(f"{CHANGE_MANAGER_CONTAINER.name}: it's outside what the code allows")
