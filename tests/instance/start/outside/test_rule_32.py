"""Rule 32 for the record's port: the setting narrows the code's range and never widens it."""

import pytest

from sds.instance.outside_settings import RECORD_PORT


@pytest.mark.parametrize("port", ["0", "65536", "-1"])
def test_rule_32_a_port_outside_the_codes_range_refuses(refused, port):
    (problem,) = refused(**{RECORD_PORT.name: port})
    assert problem.startswith(f"{RECORD_PORT.name}: it's outside what the code allows")
