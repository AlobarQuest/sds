"""Rules 12 and 18, the put-back pass's part: a container that isn't this client's, or isn't the one
the settings pin, is given nothing."""

import pytest

from tests.landlord.server_kit.conftest import Box
from tests.landlord.server_kit.put_back.test_rule_21 import INSTANCE, MANAGER, landlord_of

LIST = "/var/lib/sds-landlord/clients.toml"


def another_image(world):
    box = world.redeploy(INSTANCE)
    box.image = "registry.example.test/other@sha256:" + "9" * 64
    return box


def another_clients_network(world):
    box = world.redeploy(INSTANCE)
    world.server.add_network("sds-other-instance", "10.240.9.0/24", {"sds.client": "other"})
    box.networks.add("sds-other-instance")
    return box


def not_this_clients_network(world):
    box = world.redeploy(INSTANCE)
    box.networks = {"somewhere"}
    return box


def two_change_managers(world):
    box = world.redeploy(MANAGER)
    copy = Box(box.image, box.cpu_millicores, box.memory_mib, set(box.networks))
    world.server.boxes["a-second-one"] = copy
    return box


def a_landlord_whose_list_is_anothers(world):
    box = world.redeploy("sds-landlord")
    del box.files["/run/sds/coolify-token"]
    box.files[LIST] = (b"[clients.other]\n", 0o600, (0, 0))
    return box


def a_landlord_with_no_list(world):
    box = world.redeploy("sds-landlord")
    del box.files["/run/sds/coolify-token"], box.files[LIST]
    return box


def a_landlord_with_more_access(world):
    box = world.redeploy("sds-landlord")
    del box.files["/run/sds/coolify-token"]
    box.least_access = False
    return box


@pytest.mark.parametrize(
    ("made", "why"),
    [
        (another_image, "another image"),
        (another_clients_network, "another client's network"),
        (not_this_clients_network, "isn't on the client's network"),
        (two_change_managers, "2 containers"),
        (a_landlord_whose_list_is_anothers, "another client"),
        (a_landlord_with_no_list, "no list"),
        (a_landlord_with_more_access, "more access"),
    ],
)
def test_rule_12_a_container_that_isnt_the_one_is_given_nothing_and_said(whole, made, why):
    box = made(whole)
    before = dict(box.files), set(box.networks)
    code, line, changes = whole.put_back()
    assert code in (1, 3) and why in line["reason"]
    assert (box.files, box.networks, changes) == (*before, [])


def test_rule_12_a_pass_asks_coolify_nothing_and_makes_no_credential(whole):
    for each in (INSTANCE, MANAGER, "sds-landlord"):
        whole.redeploy(each)
    whole.coolify.sent.clear()
    code, _, changes = whole.put_back()
    assert (code, whole.coolify.sent) == (0, [])
    assert "issue credential" not in changes


def test_rule_12_a_stored_credential_the_landlord_doesnt_know_is_said_and_never_placed(whole):
    box = whole.redeploy(INSTANCE)
    whole.bitwarden.held["landlord_credential"] = "sdsl_" + "a" * 43
    hashes = whole.server.boxes[landlord_of(whole)].files["/var/lib/sds-landlord/hashes.json"]
    code, line, changes = whole.put_back()
    assert code == 1 and "isn't the one the landlord knows" in line["reason"]
    assert "/run/sds/landlord-credential" not in box.files
    assert "issue credential" not in changes
    after = whole.server.boxes[landlord_of(whole)].files["/var/lib/sds-landlord/hashes.json"]
    assert after == hashes


def test_rule_12_a_placed_credential_the_landlord_doesnt_know_is_said_and_left(whole):
    files = whole.server.boxes[INSTANCE].files
    files["/run/sds/landlord-credential"] = stale = (b"a stale one", 0o400, (1, 1))
    code, line, changes = whole.put_back()
    assert (code, changes) == (1, []) and "isn't the one the landlord knows" in line["reason"]
    assert files["/run/sds/landlord-credential"] == stale


def test_rule_12_with_no_id_for_the_credential_a_pass_says_the_kit_has_to_be_run(world):
    world.run()
    world.redeploy(INSTANCE)
    code, line, _ = world.put_back()
    assert code == 3 and "no Bitwarden ID for it: run the kit" in line["reason"]


def test_rule_12_the_kit_places_the_stored_credential_rather_than_make_another(whole):
    before = whole.server.boxes[INSTANCE].files["/run/sds/landlord-credential"]
    box = whole.redeploy(INSTANCE)
    code, _, changes = whole.run()
    assert (code, box.files["/run/sds/landlord-credential"]) == (0, before)
    assert "issue credential" not in changes


def test_rule_12_a_container_that_takes_the_name_during_a_pass_is_given_no_secret(whole):
    whole.redeploy(INSTANCE)
    read = whole.bitwarden.read

    def slowly(settings, names):
        """Another image's container takes the instance's name while Bitwarden answers."""
        whole.redeploy(INSTANCE).image = "made-up@sha256:other"
        return read(settings, names)

    whole.kit.read_secrets = slowly
    code, line, _ = whole.put_back()
    assert code == 3 and line["said"] == "couldn't check"
    new = whole.server.boxes[INSTANCE]
    assert new.files == {} and not new.running


def test_a_run_says_when_the_stored_credential_isnt_the_instances_and_only_then(world, whole):
    assert "landlord_credential" not in world.run()[1][-1]["person"]
    assert "landlord_credential" not in whole.run()[1][-1].get("person", "")
    whole.bitwarden.held["landlord_credential"] = "sdsl_" + "a" * 43
    assert "`secrets.landlord_credential` holds another" in whole.run()[1][-1]["person"]
