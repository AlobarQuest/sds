"""Rule 20, the landlord's part: it checks its settings when it starts, refuses to start on a bad
one, and names the setting. Here, each client's public names: an empty entry, a
name given twice, for one client or two, or a place for an instance's or the landlord's name, which
have no public address, refuses the start."""

import json

import pytest

from sds.landlord.__main__ import main
from tests.landlord.test_settings import GOOD

NAMES = "SDS_LANDLORD_CLIENT_NAMES"


def setting(client_a: dict[str, list[str]], client_b: dict[str, list[str]]) -> str:
    return json.dumps({"client-a": client_a, "client-b": client_b})


GOOD_B = {"change_manager": ["change-manager-b.example.test"], "apps": ["web-b.example.test"]}


@pytest.mark.parametrize(
    "given",
    [
        setting({"change_manager": [""], "apps": []}, GOOD_B),
        setting({"change_manager": ["change-manager-a.example.test"], "apps": ["   "]}, GOOD_B),
        setting({"change_manager": ["one.example.test", "one.example.test"], "apps": []}, GOOD_B),
        setting({"change_manager": ["one.example.test"], "apps": ["one.example.test"]}, GOOD_B),
        setting({"change_manager": ["change-manager-b.example.test"], "apps": []}, GOOD_B),
        setting(
            {"instance": ["instance-a.example.test"], "change_manager": [], "apps": []}, GOOD_B
        ),
        setting({"change_manager": ["client-a-instance"], "apps": []}, GOOD_B),
        json.dumps({"landlord": "landlord.example.test", "clients": {"client-b": GOOD_B}}),
        setting({"change_manager": [], "apps": ["web-b.example.test"]}, GOOD_B),
    ],
)
def test_rule_20_a_bad_public_name_refuses_the_start_naming_the_setting(capfd, given):
    assert main(GOOD | {NAMES: given}) == 2
    assert json.loads(capfd.readouterr().out)["settings"] == [NAMES]
