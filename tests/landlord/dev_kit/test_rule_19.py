"""Rule 19, the dev kit's part: a member's app can't reach its instance. Neither the instance nor
the landlord has a route on the proxy or a public name, in any file of the kit or in the runbook
that creates them, and each is called by its container's name."""

import re
import tomllib
from pathlib import Path

from sds.identity_and_secrets.private_hosts import is_a_private_name
from tests.landlord.dev_kit.conftest import KIT

OPERATIONS = Path(__file__).parents[3] / "docs" / "operations"
RUNBOOK = (OPERATIONS / "dev-coolify-run.md").read_text()
# A public name whose first label is the instance or the landlord.
PUBLIC_NAME = re.compile(r"\b(?:instance|landlord)\.(?:<dev domain>|dev\.)")


def _example(name):
    return tomllib.loads((KIT / name).read_text())


def test_rule_19_no_file_of_the_kit_or_runbook_gives_either_a_public_name():
    files = [*KIT.iterdir(), *OPERATIONS.glob("dev-*.md")]
    named = [f.name for f in files if f.is_file() and PUBLIC_NAME.search(f.read_text())]
    assert named == []


def test_rule_19_the_settings_call_each_by_its_containers_name():
    assert is_a_private_name(_example("change_manager.settings.example.toml")["instance_address"])
    assert is_a_private_name(_example("instance.settings.example.toml")["landlord_host"])


def test_rule_19_the_landlords_compose_file_gives_the_proxy_no_route():
    compose = (KIT / "landlord.compose.yaml").read_text()
    assert re.findall(r"^\s+- (traefik\..*)$", compose, re.M) == ["traefik.enable=false"]
    assert "ports:" not in compose
    assert "SERVICE_FQDN" not in compose and "SERVICE_URL" not in compose


def test_rule_19_the_runbook_creates_the_instance_with_no_domain_and_a_fixed_name():
    [create] = re.findall(r"`(coolify_create\w+\([^`]*sds-instance\"[^`]*)`", RUNBOOK)
    name = _example("change_manager.settings.example.toml")["instance_address"]
    assert "domains=" not in create and "autogenerate_domain=false" in create
    assert f'custom_internal_name="{name}"' in create


def test_rule_19_the_runbook_creates_the_landlord_with_no_domain():
    [create] = re.findall(r"`(coolify_create_service\([^`]*)`", RUNBOOK)
    assert "urls=" not in create
