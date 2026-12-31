"""Rule 21, the put-back pass's part: what a replaced container lacks goes back with no person
there, a pass run again changes nothing, and one that can't go on says so and is tried again."""

import threading

import pytest
from kit_put_back import SECRETS_LIMIT

from tests.landlord.server_kit.conftest import SDS_OWNER

INSTANCE = "testclient-instance"
MANAGER = "testclient-change-manager"
NETWORK = "sds-testclient-landlord"
SETTINGS = "/etc/sds/settings.toml"
CREDENTIAL = "/run/sds/landlord-credential"
FIRST_COPY = "/var/lib/sds-landlord/testclient.first-credential"
HASHES = "/var/lib/sds-landlord/hashes.json"
INSTANCES_FILES = {
    SETTINGS,
    "/run/sds/wardens-stop",
    CREDENTIAL,
    "/run/sds/bitwarden-token",
    "/run/sds/heartbeat-address",
}
LANDLORDS_FILES = {
    "/run/sds/github-app-key",
    "/run/sds/coolify-token",
    "/run/sds/heartbeat-address",
    "/run/sds/release-heartbeat-address",
    "/run/sds/r2-testclient",
    "/run/sds/landlord-r2",
}


def landlord_of(world):
    [name] = world.server.named("landlord-")
    return name


def test_rule_21_a_replaced_instance_runs_again_with_everything_back_and_no_person(whole):
    before = dict(whole.server.boxes[INSTANCE].files)
    new = whole.redeploy(INSTANCE)
    assert new.files == {} and NETWORK not in new.networks and not new.running
    code, line, changes = whole.put_back()
    assert (code, line["said"], line["restarted"]) == (0, "put back", [INSTANCE])
    assert new.running and NETWORK in new.networks
    assert new.files.keys() == before.keys() == INSTANCES_FILES
    # The landlord keeps no credential, so that one is new.
    assert [path for path in before if new.files[path] != before[path]] == [CREDENTIAL]
    # It starts only once it has them all.
    assert changes[-1] == f"restart {INSTANCE}"


def test_rule_21_a_replaced_landlord_is_joined_and_given_its_secrets_with_no_restart(whole):
    name = landlord_of(whole)
    before = dict(whole.server.boxes[name].files)
    new = whole.redeploy("sds-landlord")
    for path in LANDLORDS_FILES:
        del new.files[path]
    assert NETWORK not in new.networks
    code, line, changes = whole.put_back()
    assert (code, line["said"], line["restarted"]) == (0, "put back", [])
    assert NETWORK in new.networks and new.files == before
    assert all(new.files[path][1:] == (0o400, SDS_OWNER) for path in LANDLORDS_FILES)
    assert not any(each.startswith("restart") for each in changes)


def test_rule_21_a_replaced_change_manager_gets_its_settings_and_only_those(whole):
    [old] = [name for name in whole.server.boxes if "-20261222T" in name]
    settings = whole.server.boxes[old].files[SETTINGS]
    new = whole.redeploy(MANAGER)
    code, line, _ = whole.put_back()
    [name] = [name for name in whole.server.boxes if "-20261222T" in name]
    assert (code, line["put_back"], line["restarted"]) == (0, ["Change Manager's settings"], [name])
    # The instance puts its credential back.
    assert new.running and new.files == {SETTINGS: settings}
    assert whole.bitwarden.asked == []


def test_rule_21_a_second_pass_changes_and_restarts_nothing_and_asks_for_no_secret(whole):
    for each in (INSTANCE, MANAGER, "sds-landlord"):
        whole.redeploy(each)
    assert whole.put_back()[0] == 0
    whole.bitwarden.asked.clear()
    code, line, changes = whole.put_back()
    assert (code, line["said"], changes) == (0, "nothing needed", [])
    assert line["put_back"] == line["restarted"] == whole.bitwarden.asked == []
    assert line["made"] == line["removed"] == []


def test_rule_21_while_bitwarden_is_down_its_files_wait_and_the_rest_goes_back(whole):
    new = whole.redeploy(INSTANCE)
    whole.bitwarden.reason = "made up: it can't be reached"
    code, line, _ = whole.put_back()
    assert (code, line["said"]) == (3, "couldn't check")
    assert new.files.keys() == {SETTINGS, "/run/sds/wardens-stop", CREDENTIAL}
    assert NETWORK in new.networks
    for each in ("bitwarden-token", "heartbeat-address"):
        assert f"the instance's {each}: made up" in line["reason"]
    whole.bitwarden.reason = ""
    code, line, _ = whole.put_back()
    assert (code, line["restarted"]) == (0, [INSTANCE])
    assert new.files.keys() == INSTANCES_FILES


def test_rule_21_one_secret_that_cant_be_read_holds_up_no_other(whole, monkeypatch):
    new = whole.redeploy(INSTANCE)
    whole.bitwarden.held["instance_heartbeat_address"] = "not an address"
    code, line, _ = whole.put_back()
    assert code == 1
    assert line["reason"].startswith("the instance's heartbeat-address: ")
    assert new.files.keys() == INSTANCES_FILES - {"/run/sds/heartbeat-address"}


def test_rule_21_a_bitwarden_that_hangs_is_asked_no_more_past_its_share_of_the_pass(whole):
    whole.redeploy(INSTANCE)
    read = whole.bitwarden.read

    def slow(settings, names):
        whole.kit.sleep(SECRETS_LIMIT)
        return read(settings, names)

    whole.kit.read_secrets = slow
    code, line, _ = whole.put_back()
    assert (code, whole.bitwarden.asked) == (3, ["instance_token"])
    assert "Bitwarden took too long" in line["reason"]


def test_rule_21_a_restart_that_failed_is_done_by_the_next_pass(whole):
    whole.redeploy(INSTANCE)
    whole.server.failing.add("restart")
    code, line, _ = whole.put_back()
    assert (code, line["restarted"]) == (3, [])
    whole.server.failing.clear()
    code, line, changes = whole.put_back()
    assert (code, changes) == (0, [f"restart {INSTANCE}"])
    assert line["said"] == "put back"


def test_rule_21_a_place_that_failed_restarts_nothing(whole):
    whole.redeploy(MANAGER)
    whole.server.failing.add(f"write {SETTINGS}")
    code, line, changes = whole.put_back()
    assert (code, line["put_back"], changes) == (3, [], [])
    whole.server.failing.clear()
    assert whole.put_back()[0] == 0


def test_rule_21_one_part_that_fails_holds_up_no_other(whole):
    manager = whole.redeploy(MANAGER)
    whole.redeploy(INSTANCE)
    del whole.server.boxes[INSTANCE]
    code, line, _ = whole.put_back()
    assert code == 3 and f"{INSTANCE} isn't there" in line["reason"]
    assert SETTINGS in manager.files


def test_rule_21_a_container_with_its_files_that_still_doesnt_run_is_said(whole):
    whole.server.boxes[INSTANCE].running = False
    code, line, changes = whole.put_back()
    assert (code, changes) == (3, [])
    assert f"docker logs {INSTANCE}" in line["reason"]


def test_rule_21_a_pass_past_its_time_limit_says_so_and_isnt_kept_as_finished(whole):
    go_on = threading.Event()

    class Hangs:
        def __getattr__(self, name):
            go_on.wait(10)
            raise AssertionError("the pass went on")

    whole.kit.server = Hangs()
    try:
        code, line, changes = whole.put_back(str(whole.kit.settings.file), limit=0.05)
    finally:
        go_on.set()
    assert (code, changes) == (3, []) and "ran past" in line["reason"]
    assert not (whole.kit.root / "opt/sds/testclient/put-back.last.json").exists()


@pytest.mark.parametrize("stopped", [INSTANCE, "Change Manager", "the landlord"])
def test_rule_21_a_container_a_person_stopped_is_left_alone_and_said(whole, stopped):
    names = {"the landlord": "sds-landlord", "Change Manager": MANAGER}
    box = whole.redeploy(names.get(stopped, stopped))
    before = dict(box.files), set(box.networks)
    box.running, box.stopped = False, True
    code, line, changes = whole.put_back()
    assert (code, changes) == (3, []) and "is stopped" in line["reason"]
    assert (box.files, box.networks) == before


def test_rule_21_a_landlord_that_keeps_failing_at_its_start_is_said_and_never_restarted(whole):
    name = landlord_of(whole)
    whole.server.boxes[name].running = False
    code, line, changes = whole.put_back()
    assert (code, changes) == (3, []) and f"docker logs {name}" in line["reason"]


def test_rule_21_a_pass_cut_off_before_the_place_is_finished_with_the_same_credential(whole):
    landlords = whole.server.boxes[landlord_of(whole)].files
    new = whole.redeploy(INSTANCE)
    whole.server.failing.add(f"write {CREDENTIAL}")
    code, line, _ = whole.put_back()
    assert (code, line["made"]) == (3, ["the instance's landlord-credential"])
    assert "the instance's landlord-credential: " in line["reason"]
    first, hashes = landlords[FIRST_COPY][0], landlords[HASHES]
    # A place that keeps failing makes no other.
    code, line, changes = whole.put_back()
    assert (code, line["made"], changes) == (3, [], [])
    whole.server.failing.clear()
    code, line, changes = whole.put_back()
    assert code == 0 and line["made"] == line["put_back"] == ["the instance's landlord-credential"]
    assert "issue credential" not in changes
    assert new.files[CREDENTIAL][0] == first and landlords[HASHES] == hashes
    assert FIRST_COPY not in landlords
    assert whole.put_back()[2] == []


def test_rule_21_the_kit_finishes_what_a_pass_cut_off_with_the_same_credential(whole):
    landlords = whole.server.boxes[landlord_of(whole)].files
    new = whole.redeploy(INSTANCE)
    whole.server.failing.add(f"write {CREDENTIAL}")
    whole.put_back()
    first = landlords[FIRST_COPY][0]
    assert whole.run()[0] == 3
    whole.server.failing.clear()
    code, _, changes = whole.run()
    assert (code, new.files[CREDENTIAL][0]) == (0, first)
    assert "issue credential" not in changes and FIRST_COPY not in landlords


def test_rule_21_a_first_copy_the_landlord_doesnt_know_is_replaced_by_a_new_one(whole):
    landlords = whole.server.boxes[landlord_of(whole)].files
    landlords[FIRST_COPY] = (b"cut off before its hash was kept", 0o600, SDS_OWNER)
    new = whole.redeploy(INSTANCE)
    code, line, _ = whole.put_back()
    assert (code, line["made"]) == (0, ["the instance's landlord-credential"])
    assert new.files[CREDENTIAL][0].startswith(b"sdsl_") and FIRST_COPY not in landlords


def test_rule_21_a_first_copy_that_cant_be_removed_is_said_and_tried_again(whole):
    landlords = whole.server.boxes[landlord_of(whole)].files
    new = whole.redeploy(INSTANCE)
    whole.server.failing.add("rm")
    code, line, _ = whole.put_back()
    assert code == 3 and "the landlord credential's first copy: " in line["reason"]
    assert "the instance's landlord-credential" in line["put_back"]
    placed = new.files[CREDENTIAL]
    assert whole.put_back()[0] == 3
    whole.server.failing.clear()
    code, line, _ = whole.put_back()
    assert (code, line["said"]) == (0, "put back")
    assert line["removed"] == ["the landlord credential's first copy"]
    assert FIRST_COPY not in landlords and new.files[CREDENTIAL] == placed


def is_gone(world, name):
    del world.server.boxes[name]


def was_stopped(world, name):
    world.server.boxes[name].running, world.server.boxes[name].stopped = False, True


def keeps_failing(world, name):
    world.server.boxes[name].running = False


@pytest.mark.parametrize("down", [is_gone, was_stopped, keeps_failing])
def test_rule_21_while_the_landlord_is_down_no_credential_is_made_and_its_said(whole, down):
    name = landlord_of(whole)
    landlords = whole.server.boxes[name].files
    hashes = landlords[HASHES]
    new = whole.redeploy(INSTANCE)
    down(whole, name)
    code, line, changes = whole.put_back()
    assert (code, line["made"]) == (3, []) and "issue credential" not in changes
    assert "the instance's landlord-credential: " in line["reason"]
    assert CREDENTIAL not in new.files and landlords[HASHES] == hashes


def test_rule_21_a_command_the_landlord_refuses_places_nothing_and_is_said(whole):
    landlords = whole.server.boxes[landlord_of(whole)].files
    landlords[HASHES] = bad = (b"not json", 0o600, SDS_OWNER)
    new = whole.redeploy(INSTANCE)
    code, line, _ = whole.put_back()
    assert code == 1 and "making the landlord credential failed" in line["reason"]
    assert CREDENTIAL not in new.files and FIRST_COPY not in landlords
    assert landlords[HASHES] == bad


def test_rule_21_a_place_never_goes_to_a_container_that_took_the_name_after_the_check(whole):
    """The instance is replaced between the check and the place: the next pass checks the new one,
    and gives it the credential already made."""
    whole.redeploy(INSTANCE)
    place, replaced = whole.server.place_file, []

    def late(name, file, data):
        if file == "landlord-credential" and not replaced:
            replaced.append(whole.redeploy(INSTANCE))
        place(name, file, data)

    whole.server.place_file = late
    assert whole.put_back()[0] == 3
    [new] = replaced
    assert new.files == {}
    code, line, _ = whole.put_back()
    assert code == 0 and new.files.keys() == INSTANCES_FILES
    assert whole.server.issued_said.count("a new credential for") == 2
