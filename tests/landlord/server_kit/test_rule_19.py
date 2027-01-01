"""Rule 19, the kit's part: a member's app can't reach its instance. Neither the instance nor the
landlord has a route on the proxy or a public name, in any file of the kits or in their runbooks,
and each is called by its container's name. A run stops when a container is on a network it
shouldn't be, and gives the firewall SDS's own range and the apps' subnet."""

import base64
import re
import tomllib
from pathlib import Path

import pytest

from sds.identity_and_secrets.private_hosts import is_a_private_name
from tests.landlord.server_kit.conftest import KIT, Box

OPERATIONS = Path(__file__).parents[3] / "docs" / "operations"
# A public name whose first label is the instance or the landlord.
PUBLIC_NAME = re.compile(r"\b(?:instance|landlord)\.(?:<dev domain>|dev\.|example\.test)")


@pytest.fixture
def settled(world):
    """The server once the kit's run has nothing left to change."""
    assert world.run()[0] == 0
    assert world.run()[2] == []
    return world


def test_rule_19_no_file_of_the_kits_or_runbooks_gives_either_a_public_name():
    kits = [*KIT.iterdir(), *(KIT.parent / "dev").iterdir()]
    files = [*kits, *OPERATIONS.glob("dev-*.md"), OPERATIONS / "server-run.md"]
    named = [f.name for f in files if f.is_file() and PUBLIC_NAME.search(f.read_text())]
    assert named == []


def test_rule_19_the_settings_call_each_by_its_containers_name(world):
    world.run()
    boxes = world.server.boxes
    [landlord] = world.server.named("landlord-")
    [change_manager] = [name for name in boxes if "-20261222T" in name]
    settings = {
        name: tomllib.loads(boxes[name].files["/etc/sds/settings.toml"][0].decode())
        for name in ("testclient-instance", change_manager)
    }
    assert settings["testclient-instance"]["landlord_host"] == landlord
    assert settings[change_manager]["instance_address"] == "testclient-instance"
    assert is_a_private_name(landlord) and is_a_private_name("testclient-instance")


def test_rule_19_the_landlords_compose_file_gives_the_proxy_no_route():
    compose = (KIT / "landlord.compose.yaml").read_text()
    assert re.findall(r"^\s+- (traefik\..*)$", compose, re.M) == ["traefik.enable=false"]
    assert "ports:" not in compose
    assert "SERVICE_FQDN" not in compose and "SERVICE_URL" not in compose


def test_rule_19_coolify_is_asked_for_neither_a_domain_nor_a_route(world):
    world.run()
    creates = {given.get("name"): given for how, _, given in world.coolify.sent if how == "POST"}
    instance, landlord = creates["testclient-instance"], creates["sds-landlord"]
    assert "domains" not in instance and instance["autogenerate_domain"] is False
    assert base64.b64decode(instance["custom_labels"]) == b"traefik.enable=false"
    assert instance["custom_internal_name"] == "testclient-instance"
    assert "urls" not in landlord


def test_rule_19_a_members_app_shares_no_network_with_the_instance(world):
    world.run()
    assert "sds-testclient-apps" not in world.server.boxes["testclient-instance"].networks


def test_rule_19_a_run_stops_on_an_instance_thats_on_an_apps_network(settled):
    settled.server.boxes["testclient-instance"].networks.add("sds-testclient-apps")
    code, lines, _ = settled.run()
    assert (code, lines[-1]["at"]) == (1, "networks' members")


def test_rule_19_a_run_stops_on_another_container_on_the_landlords_network(settled):
    settled.server.boxes["made-up-app"] = Box("made-up", 1, 1, {"sds-testclient-landlord"})
    code, lines, _ = settled.run()
    assert (code, lines[-1]["at"]) == (1, "networks' members")


def test_rule_19_a_run_stops_on_a_network_of_sdss_outside_the_firewalls_ranges(settled):
    settled.server.add_network("sds-apps", "10.9.0.0/24", {"sds.network": "apps"})
    code, lines, _ = settled.run()
    assert (code, lines[-1]["at"]) == (1, "standing networks")


@pytest.mark.parametrize("name", ["reserved_range", "apps_subnet"])
def test_rule_19_the_firewall_is_given_sdss_own_range_and_the_apps_subnet(settled, name):
    assert str(settled.kit.settings.server[name]) in settled.server.rules_for


def test_rule_19_put_back_leaves_an_instance_thats_on_another_clients_network(settled):
    labels = {"sds.client": "secondclient", "sds.network": "apps"}
    settled.server.add_network("sds-secondclient-apps", "10.240.240.0/24", labels)
    settled.redeploy("testclient-instance").networks.add("sds-secondclient-apps")
    code, line, changes = settled.put_back()
    assert (code, line["answer"]) == (1, "failed")
    assert not [each for each in changes if "testclient-instance" in each]
