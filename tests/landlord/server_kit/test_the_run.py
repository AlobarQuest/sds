"""What a run does when it's refused, when what stands isn't as the settings give it, and when
Coolify or a container doesn't answer."""

import fcntl
import json

import pytest
from kit import main
from kit_derived import read_settings
from kit_run import WAIT
from kit_server import Ran

from sds.landlord.client_list import KEPT
from tests.landlord.server_kit.conftest import CLIENTS_FILE, EXAMPLE, world_for
from tests.landlord.server_kit.test_rule_35 import RUNBOOK


def never(settings):
    raise AssertionError("the kit was built")


def said(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_only_root_runs_it(capsys):
    assert main([str(EXAMPLE)], kit_for=never, user=lambda: 1000) == 3
    [line] = said(capsys)
    assert line["reason"] == "run it as root"


def test_two_runs_never_act_at_once_whatever_file_each_is_given(tmp_path, capsys):
    with (tmp_path / "lock").open("a") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        assert (
            main([str(EXAMPLE)], kit_for=never, user=lambda: 0, lock=tmp_path / "lock", wait=0) == 3
        )
    [line] = said(capsys)
    assert line["reason"] == "another run is going"


def test_the_command_runs_the_steps_and_the_check_alone_changes_nothing(
    world, changed_settings, capsys, tmp_path
):
    path = changed_settings()
    assert (
        main([str(path)], kit_for=lambda _: world.fresh(), user=lambda: 0, lock=tmp_path / "lock")
        == 0
    )
    world.put_back()
    world.server.changes.clear()
    assert (
        main(
            ["--check", str(path)],
            kit_for=lambda _: world.fresh(),
            user=lambda: 0,
            lock=tmp_path / "lock",
        )
        == 0
    )
    assert world.server.changes == []
    assert said(capsys)[-1]["answer"] == "passed"


def test_an_image_the_registry_refuses_is_a_persons_step(world):
    world.server.not_pulled.add(world.kit.settings.images["record"])
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (4, "images")
    assert "the record image" in lines[-2]["reason"]


def test_a_container_that_never_shows_is_couldnt_check_and_the_next_run_goes_on(world):
    world.coolify.slow = True
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, "landlord")
    assert f"{WAIT:.0f} seconds" in lines[-2]["reason"]
    world.coolify.slow = False
    assert world.run()[0] == 0


def test_a_finished_run_says_the_instance_has_no_heartbeats_address_and_where_its_told_how(world):
    said = world.run()[1][-1]["person"]
    assert "sends no heartbeat until a person places its address" in said
    assert "## The instance's health and heartbeat" in RUNBOOK.read_text()
    files = world.server.boxes["testclient-instance"].files
    files["/run/sds/heartbeat-address"] = (b"a made-up address", 0o400, (1, 1))
    _, lines, changes = world.run()
    assert "heartbeat" not in lines[-1]["person"]
    assert changes == []


def test_an_instance_that_never_answers_is_couldnt_check(world):
    world.server.unhealthy.add("testclient-instance")
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, "instance's files")


def test_the_landlord_is_started_again_on_changed_settings_and_keeps_its_state(
    world, tmp_path, capsys, changed_settings
):
    world.run()
    [landlord] = world.server.named("landlord-")
    hashes = world.server.boxes[landlord].files["/var/lib/sds-landlord/hashes.json"]
    path = changed_settings(('SDS_LANDLORD_LOGS_LINES = "1000"', 'SDS_LANDLORD_LOGS_LINES = "500"'))
    world.kit.settings = read_settings(path)
    code, lines, changes = world.run()
    assert code == 0
    assert {"landlord", "landlord's files"} <= set(lines[-1]["changed"])
    box = world.server.boxes[landlord]
    assert box.environment["SDS_LANDLORD_LOGS_LINES"] == "500"
    assert box.files["/var/lib/sds-landlord/hashes.json"] == hashes
    # Its placed files are on a volume, so it has them from its first moment.
    assert {"/run/sds/coolify-token", "/run/sds/github-app-key"} <= box.files.keys()
    assert not any(landlord in each and "/run/sds" in each for each in changes)
    assert "sds-testclient-landlord" in box.networks
    assert world.run()[2] == []


def test_other_names_served_here_give_the_instance_and_change_manager_new_host_entries(
    world, changed_settings
):
    world.run()
    names = '["id.example.test", "alerts.example.test"]'
    path = changed_settings(('served_here = ["id.example.test"]', f"served_here = {names}"))
    world.kit.settings = read_settings(path)
    assert world.run()[0] == 0
    [change_manager] = [name for name in world.server.boxes if "-20261222T" in name]
    served = {f"{name}:10.240.251.254" for name in ("id.example.test", "alerts.example.test")}
    assert world.server.boxes[change_manager].hosts == served
    assert served < world.server.boxes["testclient-instance"].hosts
    assert "/run/sds/change-manager-credential" in world.server.boxes[change_manager].files
    assert world.run()[2] == []


def test_a_replaced_proxy_is_put_back_at_its_fixed_address_and_changes_nothing_else(world):
    world.run()
    proxy = world.server.boxes["coolify-proxy"]
    before = dict(proxy.addresses)
    assert {str(each) for each in before.values()} == {"10.240.250.254", "10.240.251.254"}
    proxy.networks, proxy.addresses = {"coolify", "sds-testclient-apps"}, {}
    code, _, changes = world.run()
    assert (code, proxy.addresses) == (0, before)
    assert changes == [
        "disconnect coolify-proxy sds-testclient-apps",
        "connect coolify-proxy sds-testclient-apps",
        "connect coolify-proxy sds-testclient-instance",
    ]


def test_a_landlord_whose_probe_doesnt_pass_is_couldnt_check(world):
    world.server.launches_are_refused = True
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, "landlord's readiness")


def test_another_client_on_the_landlords_list_is_never_dropped(world):
    world.run()
    [landlord] = world.server.named("landlord-")
    files = world.server.boxes[landlord].files
    path = "/var/lib/sds-landlord/clients.toml"
    other = b"[clients.somebody-else]\n"
    files[path] = (other, 0o600, (0, 0))
    code, lines, changes = world.run()
    assert (code, changes) == (3, [])
    assert "run the kit for somebody-else first" in lines[-2]["reason"]
    assert lines[-1]["at"] == "clients on the server"
    assert files[path][0] == other


def test_a_secret_already_placed_is_never_replaced(world):
    """A rotation may have placed a newer one than the first run's."""
    world.run()
    [change_manager] = [name for name in world.server.boxes if "-20261222T" in name]
    path = "/run/sds/change-manager-credential"
    world.server.boxes[change_manager].files[path] = (b"a newer one", 0o400, (1, 1))
    assert world.run()[2] == []
    assert world.server.boxes[change_manager].files[path][0] == b"a newer one"


def test_a_landlord_credential_the_landlord_doesnt_know_is_made_again(world):
    world.run()
    path = "/run/sds/landlord-credential"
    files = world.server.boxes["testclient-instance"].files
    files[path] = (b"a stale one", 0o400, (1, 1))
    assert world.run()[0] == 0
    assert files[path][0].startswith(b"sdsl_")
    assert world.run()[2] == []


def test_a_landlords_refusal_of_change_manager_is_failed_with_its_reason(world):
    world.server.failing.add("ask")
    code, lines, _ = world.run()
    assert code == 1
    assert lines[-2]["reason"] == "the ask for Change Manager: over_share"


def test_a_missing_destination_names_only_the_one_missing(tmp_path, capsys):
    world = world_for(tmp_path, capsys)
    world.coolify.person_adds_destinations()
    del world.coolify.destinations["sds-testclient-apps"]
    code, lines, _ = world.run()
    assert code == 4
    assert "sds-testclient-apps" in lines[-2]["reason"]
    assert "sds-testclient-instance" not in lines[-2]["reason"]


def test_settings_placed_by_a_run_that_stopped_before_its_restart_are_restarted_on(
    world, changed_settings
):
    world.run()
    world.kit.settings = read_settings(changed_settings(("pass_every = 30", "pass_every = 60")))
    world.server.failing.add("restart")
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, "instance's files")
    world.server.failing.clear()
    code, _, changes = world.run()
    assert (code, changes[0]) == (0, "restart testclient-instance")
    # The settings are read from another file now, so the put-back timer is changed too.
    assert all(each.startswith("systemctl") for each in changes[1:])
    assert world.run()[2] == []


def test_a_stopped_instance_is_started_with_its_files(world):
    world.run()
    world.server.boxes["testclient-instance"].running = False
    assert world.run()[2] == ["restart testclient-instance"]


def test_an_instance_coolify_deploys_from_another_image_is_given_no_secret(world):
    world.run()
    [app] = [e for e in world.coolify.resources.values() if e["name"] == "testclient-instance"]
    app["docker_registry_image_tag"] = "9" * 64
    del world.server.boxes["testclient-instance"]
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "instance")
    assert world.server.boxes["testclient-instance"].files == {}


@pytest.mark.parametrize("name", ["testclient-credential", "testclient.first-credential"])
def test_a_copy_of_a_credential_left_in_the_landlord_is_removed(world, name):
    world.run()
    [landlord] = world.server.named("landlord-")
    files = world.server.boxes[landlord].files
    left = f"/var/lib/sds-landlord/{name}"
    files[left] = (b"a made-up copy", 0o600, (1, 1))
    assert world.run()[0] == 0
    assert left not in files


def test_a_range_that_leaves_a_standing_network_out_changes_nothing(world, changed_settings):
    world.run()
    world.kit.settings = read_settings(changed_settings(("10.240.", "10.250.")))
    code, lines, changes = world.run()
    assert (code, changes, lines[-1]["at"]) == (1, [], "standing networks")


def test_a_launch_standing_outside_the_launches_range_changes_nothing(world):
    world.server.add_network("launch-made-up", "10.240.200.0/28", {"sds.landlord": "launch"})
    code, lines, changes = world.run()
    assert (code, changes, lines[-1]["at"]) == (1, [], "standing networks")


def test_a_private_address_of_the_servers_own_proves_nothing_and_changes_nothing(world):
    world.server.routes += "local 169.254.169.254 dev docker0 table local scope host\n"
    code, lines, changes = world.run()
    assert (code, changes, lines[-1]["at"]) == (1, [], "probe's private address")


def test_another_app_host_changes_the_landlords_list_and_never_restarts_the_landlord(
    world, changed_settings
):
    world.run()
    [landlord] = world.server.named("landlord-")
    hosts = '["member.example.test", "other.example.test"]'
    path = changed_settings(('app_hosts = ["member.example.test"]', f"app_hosts = {hosts}"))
    world.kit.settings = read_settings(path)
    code, _, changes = world.run()
    assert code == 0
    # The instance's own host entries change with it, so it's deployed again; the landlord isn't.
    assert [each for each in changes if landlord in each] == [f"change list {landlord}"]
    assert not any("/services" in each for each in changes)
    listed = world.server.boxes[landlord].files["/var/lib/sds-landlord/clients.toml"][0]
    assert b"other.example.test" in listed
    assert world.run()[2] == []


@pytest.mark.parametrize(
    ("said", "exits", "reason"),
    [
        ('{"answer": "failed", "problems": ["clients.a: one", "clients.b: two"]}\n', 1, "one; cl"),
        # Docker's own exit for a container that isn't running: the list was never checked.
        ("", 3, "it exited 1"),
    ],
)
def test_a_list_not_changed_stops_the_run_and_says_why(world, monkeypatch, said, exits, reason):
    monkeypatch.setattr(world.server, "_change_list", lambda name, given: Ran(1, said))
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (exits, "landlord's list")
    assert reason in lines[-2]["reason"]


@pytest.mark.parametrize(
    ("in_place", "exits", "reason"),
    [
        (None, 3, "run the kit for somebody-else first"),
        (b"[clients.testclient]\n", 1, "last good list holds somebody-else"),
        (b"not toml [", 1, "can't be read: TOMLDecodeError"),
        (b"clients = 5\n", 1, "aren't a table"),
    ],
)
def test_another_client_on_the_last_good_list_is_never_dropped_while_the_one_in_place_is_bad(
    world, in_place, exits, reason
):
    world.run()
    [landlord] = world.server.named("landlord-")
    files = world.server.boxes[landlord].files
    del files[CLIENTS_FILE]
    if in_place is not None:
        files[CLIENTS_FILE] = (in_place, 0o600, (0, 0))
    kept = f"/var/lib/sds-landlord/launches/{KEPT}"
    files[kept] = (b"[clients.somebody-else]\n", 0o600, (0, 0))
    before = dict(files)
    code, lines, changes = world.run()
    assert (code, changes, files) == (exits, [], before)
    assert reason in lines[-2]["reason"]


def test_a_settings_file_that_still_gives_a_stored_credential_is_refused_by_name(
    changed_settings, capsys, tmp_path
):
    line = 'landlord_credential = "00000000-0000-4000-8000-000000000017"'
    path = changed_settings(("[secrets]\n", f"[secrets]\n{line}\n"))
    assert main([str(path)], kit_for=never, user=lambda: 0, lock=tmp_path / "lock") == 1
    [refusal] = said(capsys)
    assert refusal["problems"] == ["secrets.landlord_credential: nothing declares it"]
