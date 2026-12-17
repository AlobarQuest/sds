"""Rule 20, the landlord's part: it checks its settings when it starts, refuses to start on a bad
one, and names the setting. Here, the names a client's containers call through the proxy: an empty
entry, or a name given twice, for one client or two, refuses the start."""

import json

import pytest

from sds.landlord.__main__ import main
from tests.landlord.test_settings import GOOD

NAMES = "SDS_LANDLORD_CLIENT_NAMES"


def setting(client_a: dict[str, list[str]], client_b: dict[str, list[str]]) -> str:
    clients = {"client-a": client_a, "client-b": client_b}
    return json.dumps({"landlord": "landlord.example.test", "clients": clients})


GOOD_B = {"instance": ["instance-b.example.test"], "apps": ["web-b.example.test"]}


@pytest.mark.parametrize(
    "given",
    [
        setting({"instance": [""], "apps": []}, GOOD_B),
        setting({"instance": ["instance-a.example.test"], "apps": ["   "]}, GOOD_B),
        setting({"instance": ["one.example.test", "one.example.test"], "apps": []}, GOOD_B),
        setting({"instance": ["one.example.test"], "apps": ["one.example.test"]}, GOOD_B),
        setting({"instance": ["landlord.example.test"], "apps": []}, GOOD_B),
        setting({"instance": [], "apps": ["web-b.example.test"]}, GOOD_B),
    ],
)
def test_rule_20_an_empty_entry_or_a_name_given_twice_refuses_the_start_naming_it(capfd, given):
    assert main(GOOD | {NAMES: given}) == 2
    assert json.loads(capfd.readouterr().out)["settings"] == [NAMES]
