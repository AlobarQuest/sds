"""What every client on a server shares, and what's one client's alone. A run compares its settings
file with each other client's before it changes anything, and changes nothing when they don't
fit."""

import json
import subprocess
import sys
from dataclasses import replace

import pytest
from kit import results_of
from kit_clients import places
from kit_derived import read_settings
from kit_landlord import CHECK_LIST
from kit_others import CHECK

from sds.landlord.created import APP, created_record
from sds.landlord.journal import Journal
from tests.landlord.server_kit.conftest import CLIENTS_FILE
from tests.landlord.server_kit.two_clients.conftest import FIRSTS_ID as FIRSTS
from tests.landlord.server_kit.two_clients.conftest import SECONDS_ID as SECONDS

# Each client's Bitwarden IDs, but for their last four digits.
FIRSTS_ID, SECONDS_ID = FIRSTS + "0" * 8, SECONDS + "0" * 8
# One the landlord created for the first client.
AN_APPS_RECORD = created_record("testclient", APP, "madeupappsuuid0001", 50, 64)


def changed(world, old, new):
    """The world's own settings file with `new` in place of `old`."""
    path = world.kit.settings.file
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new))
    world.kit.settings = read_settings(path)


def assert_refused(empty, *reasons, code=1):
    """The second client's run stops before it changes anything, for each of `reasons`, and
    `--check` says the same."""
    files = {p: p.read_bytes() for p in empty.first.kit.root.rglob("*") if p.is_file()}
    exits, lines, changes = empty.second.run()
    assert (exits, changes, lines[-1]["at"]) == (code, [], CHECK)
    assert all(each in lines[-2]["reason"] for each in reasons), lines[-2]["reason"]
    assert {p: p.read_bytes() for p in empty.first.kit.root.rglob("*") if p.is_file()} == files
    [found] = [each for each in results_of(empty.second.fresh()) if each.check == CHECK]
    assert found.answer.value == lines[-2]["answer"] and found.reason == lines[-2]["reason"]


@pytest.fixture
def one(empty):
    """The first client is on the server, and the second's run is still to come."""
    code, lines, _ = empty.first.run()
    assert code == 0, lines[-2:]
    return empty


@pytest.mark.parametrize(
    ("old", "new", "named"),
    [
        ("sds-landlord@sha256:1111", "sds-landlord@sha256:5555", "images.landlord"),
        (
            "[limits.landlord]\ncpu_millicores = 200",
            "[limits.landlord]\ncpu_millicores = 300",
            "limits.landlord",
        ),
        ('LOGS_LINES = "1000"', 'LOGS_LINES = "2000"', "landlord.SDS_LANDLORD_LOGS_LINES"),
        ('["id.example.test"]', '["id.example.test", "more.example.test"]', "server.served_here"),
        ("10.240.0.0/17", "10.240.0.0/18", "server.launch_subnet"),
        ("placeholderserveruuid001", "placeholderserveruuid002", "coolify.server"),
        ("[server]\n", "[server]\nput_back_every = 300\n", "server.put_back_every"),
        ("192.0.2.10", "192.0.2.11", "server.address"),
        (
            f'landlord_project = "{FIRSTS_ID}0010"',
            f'landlord_project = "{FIRSTS_ID}0099"',
            "secrets.landlord_project",
        ),
        ("made-up-landlord", "another-landlords", "backups.landlord"),
    ],
)
def test_a_shared_setting_that_differs_is_named_and_nothing_is_changed(one, old, new, named):
    changed(one.second, old, new)
    assert_refused(one, "testclient's file gives another value", named)


def test_a_copy_that_differs_never_takes_the_place_of_the_file_in_use(clients):
    path = clients.second.kit.settings.file
    copy = path.with_suffix(".copy")
    copy.write_text(path.read_text())
    clients.second.kit.settings = read_settings(copy)
    changed(clients.second, 'LOGS_LINES = "1000"', 'LOGS_LINES = "2000"')
    assert_refused(clients, "landlord.SDS_LANDLORD_LOGS_LINES")


def test_every_shared_setting_that_differs_is_named(one):
    changed(one.second, 'LOGS_LINES = "1000"', 'LOGS_LINES = "2000"')
    changed(one.second, "192.0.2.10", "192.0.2.11")
    assert_refused(one, "server.address, landlord.SDS_LANDLORD_LOGS_LINES")


@pytest.mark.parametrize(
    ("second", "first", "reason"),
    [
        (
            "10.240.240.0/24",
            "10.240.250.0/25",
            "apps_subnet overlaps testclient's server.apps_subnet",
        ),
        (
            "10.240.241.0/24",
            "10.240.250.128/25",
            "instance_subnet overlaps testclient's server.apps_subnet",
        ),
        ("10.240.239.0/24", "10.240.249.0/24", "overlaps testclient's server.landlord_subnet"),
        ("second.example.test", "member.example.test", "the same public name as"),
        ("second.example.test", "change-manager.example.test", "the same public name as"),
        ("owner/secondclient-member", "owner/testclient-member", "the same repository as"),
        (SECONDS_ID + "0002", FIRSTS_ID + "0002", "bitwarden_sds_project is testclient's"),
        (SECONDS_ID + "0003", FIRSTS_ID + "0002", "testclient's instance.bitwarden_sds"),
        (SECONDS_ID + "0013", FIRSTS_ID + "0013", "secrets.instance_token"),
        (SECONDS_ID + "0005", FIRSTS_ID + "0005", "instance.record_password_secret"),
        ("second-bucket", "made-up-client", "backups.client.bucket"),
        (
            "sds-secondclient-change-manager",
            "sds-testclient-change-manager",
            "instance.change_manager",
        ),
    ],
)
def test_what_belongs_to_another_client_is_refused_before_anything_is_made(
    one, second, first, reason
):
    changed(one.second, second, first)
    assert_refused(one, reason)


def test_two_subnets_that_overlap_are_refused_before_any_network_is_made(empty):
    """The first client's run stopped before it made a network, so only its file gives its own."""
    empty.server.failing.add("firewall")
    assert empty.first.run()[2]
    empty.server.failing.clear()
    assert not any(name.startswith("sds-") for name in empty.server.networks_)
    changed(empty.second, "10.240.240.0/24", "10.240.251.0/24")
    assert_refused(empty, "server.apps_subnet overlaps testclient's server.instance_subnet")


def test_an_app_the_landlord_created_for_another_client_is_refused(one):
    one.server.created["made-up-app"] = AN_APPS_RECORD
    changed(
        one.second, "[client.apps]\n", '[client.apps]\nsecondclient-app = "madeupappsuuid0001"\n'
    )
    assert_refused(one, "the landlord wouldn't take the client")


@pytest.mark.parametrize("name", ["secondclient-instance", "made-up-container"])
def test_a_container_across_two_clients_networks_is_refused(one, name):
    """The instance has the second client's name, and the other stands on its network."""
    one.second.run()
    box = replace(one.server.boxes["secondclient-instance"], networks=set())
    one.server.boxes[name] = box
    box.networks |= {"sds-secondclient-instance", "sds-testclient-apps"}
    assert_refused(one, f"{name} is on another client's network")


def test_a_network_of_another_clients_in_its_subnet_is_refused(one):
    """One whose settings file no longer gives it."""
    labels = {"sds.client": "testclient", "sds.network": "apps"}
    one.server.add_network("made-up-older", "10.240.240.0/24", labels)
    assert_refused(one, "made-up-older, another client's network, has server.apps_subnet")


def test_another_clients_bad_file_stops_the_run_and_says_whose_it_is(one):
    path = one.first.kit.settings.file
    path.write_text(path.read_text().replace("probe_port = 22", "probe_port = 0"))
    assert_refused(one, "testclient's settings file is refused", "server.probe_port")


def test_two_files_moved_at_once_are_found_again_by_a_run_for_each(clients):
    for world in clients:
        moved = world.kit.settings.file.with_suffix(".moved")
        world.kit.settings.file.rename(moved)
        world.kit.settings = read_settings(moved)
    code, lines, _ = clients.first.run()
    assert (code, lines[-1]["at"], lines[-1]["changed"]) == (3, CHECK, ["moved settings file"])
    assert "run the kit for secondclient first" in lines[-2]["reason"]
    for world in (clients.second, clients.first):
        assert world.run()[0] == 0
    assert clients.first.passes("--all")[0] == 0


@pytest.mark.parametrize("gone", ["the place", "the file", "another's file"])
def test_a_client_whose_settings_file_isnt_known_is_couldnt_check(one, gone):
    place = places(one.first.kit.root)["testclient"]
    if gone == "the place":
        place.unlink()
    elif gone == "the file":
        one.first.kit.settings.file.unlink()
    else:
        place.write_text(str(one.second.kit.settings.file))
    assert_refused(one, "run the kit for testclient first", code=3)


def lists_check(folder, given, served=("id.example.test",)):
    """The kit's own check of a list, run whole beside the landlord's records in `folder`."""
    command = [sys.executable, "-c", CHECK_LIST, str(folder), json.dumps(served)]
    ran = subprocess.run(command, input=given, capture_output=True)
    return ran.returncode, json.loads(ran.stdout)


def test_the_check_of_a_list_goes_by_the_landlords_own_reader_and_records(clients, tmp_path):
    given = clients.landlord.files[CLIENTS_FILE][0]
    assert lists_check(tmp_path, given) == (0, {"answer": "passed", "problems": []})
    code, said = lists_check(tmp_path, given, ("member.example.test",))
    assert (code, said["answer"]) == (1, "failed") and "same public name" in said["problems"][0]
    # The list gives the second client's repository this name.
    Journal(tmp_path).write_created("secondclient-member", AN_APPS_RECORD)
    code, said = lists_check(tmp_path, given)
    assert (code, said["answer"]) == (1, "failed") and "same name" in said["problems"][0]
    [record] = (tmp_path / "created").iterdir()
    record.write_text("not a record")
    code, said = lists_check(tmp_path, given)
    assert (code, said["answer"]) == (1, "couldn't check")
