"""Rules 12 and 18, the put-back pass's part: a container that isn't this client's, or isn't the one
the settings pin, is given nothing."""

import json

import pytest

from sds.landlord.credentials import hash_of, new_credential, read_hashes, who_is_asking
from tests.landlord.server_kit.conftest import Box
from tests.landlord.server_kit.put_back.test_rule_21 import INSTANCE, MANAGER, landlord_of

LIST = "/var/lib/sds-landlord/clients.toml"
HASHES = "/var/lib/sds-landlord/hashes.json"
CREDENTIAL = "/run/sds/landlord-credential"
NAME = "the instance's landlord-credential"


def asking(world, credential):
    """The client the landlord's own check takes `credential` for, by the hashes it keeps now."""
    path = world.kit.root / "hashes.json"
    path.write_bytes(world.server.boxes[landlord_of(world)].files[HASHES][0])
    return who_is_asking(f"Bearer {credential}", read_hashes(path))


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
        (a_landlord_whose_list_is_anothers, "doesn't hold the client"),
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


def test_rule_12_a_pass_asks_coolify_nothing(whole):
    for each in (INSTANCE, MANAGER, "sds-landlord"):
        whole.redeploy(each)
    whole.coolify.sent.clear()
    code, _, _ = whole.put_back()
    assert (code, whole.coolify.sent) == (0, [])


def test_rule_12_the_new_credential_is_the_clients_alone_and_ends_only_its_old_one(whole):
    others = new_credential().reveal()
    files = whole.server.boxes[landlord_of(whole)].files
    hashes = json.loads(files[HASHES][0]) | {"other": hash_of(others)}
    files[HASHES] = (json.dumps(hashes).encode(), *files[HASHES][1:])
    old = whole.server.boxes[INSTANCE].files[CREDENTIAL][0].decode()
    assert asking(whole, old) == "testclient"
    new = whole.redeploy(INSTANCE)
    code, line, _ = whole.put_back()
    assert (code, line["client"], line["made"]) == (0, "testclient", [NAME])
    assert NAME in line["put_back"]
    assert asking(whole, new.files[CREDENTIAL][0].decode()) == "testclient"
    assert asking(whole, old) is None
    assert asking(whole, others) == "other"


@pytest.mark.parametrize("each", [MANAGER, "sds-landlord"])
def test_rule_12_another_part_replaced_leaves_the_credential_as_it_is(whole, each):
    before = whole.server.boxes[INSTANCE].files[CREDENTIAL]
    whole.redeploy(each)
    code, line, changes = whole.put_back()
    assert (code, line["made"]) == (0, []) and "issue credential" not in changes
    assert whole.server.boxes[INSTANCE].files[CREDENTIAL] == before


def test_rule_12_a_credential_a_person_had_made_is_neither_placed_nor_removed_by_a_pass(whole):
    files = whole.server.boxes[landlord_of(whole)].files
    path = "/var/lib/sds-landlord/testclient-credential"
    files[path] = persons = (b"a made-up copy", 0o600, (1, 1))
    new = whole.redeploy(INSTANCE)
    assert whole.put_back()[0] == 0
    assert files[path] == persons and new.files[CREDENTIAL][0] != persons[0]


def test_rule_12_a_placed_credential_the_landlord_doesnt_know_is_said_and_left(whole):
    files = whole.server.boxes[INSTANCE].files
    files["/run/sds/landlord-credential"] = stale = (b"a stale one", 0o400, (1, 1))
    code, line, changes = whole.put_back()
    assert (code, changes) == (1, []) and "isn't the one the landlord knows" in line["reason"]
    assert files["/run/sds/landlord-credential"] == stale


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
