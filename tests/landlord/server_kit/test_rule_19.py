"""Rule 19, the kit's part: a member's app can't reach its instance. Neither the instance nor the
landlord has a route on the proxy or a public name, in any file of the kits or in their runbooks,
and each is called by its container's name."""

import base64
import re
import tomllib
from pathlib import Path

from sds.identity_and_secrets.private_hosts import is_a_private_name
from tests.landlord.server_kit.conftest import KIT

OPERATIONS = Path(__file__).parents[3] / "docs" / "operations"
# A public name whose first label is the instance or the landlord.
PUBLIC_NAME = re.compile(r"\b(?:instance|landlord)\.(?:<dev domain>|dev\.|example\.test)")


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
