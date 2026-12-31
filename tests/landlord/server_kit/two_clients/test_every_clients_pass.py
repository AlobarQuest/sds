"""The one timer's put-back pass serves every client on the server: each from its own settings file,
with a turn, a time limit, and a line of its own. The landlord's own files go back once."""

import json
import threading

import put_back
import pytest
from kit_clients import places
from kit_lock import held

FIRST, SECOND = "testclient-instance", "secondclient-instance"
SETTINGS = "/etc/sds/settings.toml"
LANDLORDS_FILES = {
    "/run/sds/github-app-key",
    "/run/sds/coolify-token",
    "/run/sds/heartbeat-address",
    "/run/sds/release-heartbeat-address",
    "/run/sds/landlord-r2",
    "/run/sds/r2-testclient",
    "/run/sds/r2-secondclient",
}


def answers(lines):
    return {line["client"]: line["answer"] for line in lines}


def test_each_clients_replaced_instance_runs_again_with_its_own_settings(clients):
    before = {name: clients.server.boxes[name].files[SETTINGS] for name in (FIRST, SECOND)}
    assert before[FIRST] != before[SECOND]
    for world, name in zip(clients, before, strict=True):
        world.redeploy(name)
    code, lines, _ = clients.first.passes("--all")
    assert (code, answers(lines)) == (0, {"secondclient": "passed", "testclient": "passed"})
    for name, settings in before.items():
        assert clients.server.boxes[name].running
        assert clients.server.boxes[name].files[SETTINGS] == settings
    code, lines, changes = clients.first.passes("--all")
    assert (code, changes) == (0, []) and {line["said"] for line in lines} == {"nothing needed"}


def test_a_replaced_landlord_joins_both_networks_and_gets_each_file_once(clients):
    new = clients.first.redeploy("sds-landlord")
    before = dict(new.files)
    for path in LANDLORDS_FILES:
        del new.files[path]
    code, _, changes = clients.first.passes("--all")
    assert code == 0 and new.files == before
    written = [each for each in changes if each.startswith("write landlord-")]
    assert len(written) == len(LANDLORDS_FILES)
    assert new.networks >= {"sds-testclient-landlord", "sds-secondclient-landlord"}


def bad_settings(clients, _):
    path = clients.second.kit.settings.file
    path.write_text(path.read_text().replace("probe_port = 22", "probe_port = 0"))


def no_settings(clients, _):
    clients.second.kit.settings.file.unlink()


def anothers_settings(clients, _):
    place = places(clients.first.kit.root)["secondclient"]
    place.write_text(str(clients.first.kit.settings.file))


def no_instance(clients, _):
    del clients.server.boxes[SECOND]


def too_slow(clients, monkeypatch):
    act = put_back.put_back

    def slow(kit):
        if kit.settings.name == "secondclient":
            threading.Event().wait(5)
        return act(kit)

    monkeypatch.setattr(put_back, "put_back", slow)


@pytest.mark.parametrize(
    ("breaks", "answer", "exits"),
    [
        (bad_settings, "failed", 1),
        (no_settings, "failed", 1),
        (anothers_settings, "failed", 1),
        (no_instance, "couldn't check", 3),
        (too_slow, "couldn't check", 3),
    ],
)
def test_one_clients_pass_that_fails_holds_up_no_other(clients, monkeypatch, breaks, answer, exits):
    """The second client's comes first, by its name."""
    new = clients.first.redeploy(FIRST)
    breaks(clients, monkeypatch)
    code, lines, _ = clients.first.passes("--all", limit=1.0)
    assert [line["client"] for line in lines] == ["secondclient", "testclient"]
    assert (code, answers(lines)) == (exits, {"secondclient": answer, "testclient": "passed"})
    assert new.running and SETTINGS in new.files


def test_every_pass_gives_way_while_the_kit_has_the_lock(clients):
    with held(clients.first.kit.root / "sds-kit.lock"):
        code, lines, changes = clients.first.passes("--all")
    assert (code, changes, len(lines)) == (3, [], 2)
    assert all("gave way" in line["reason"] for line in lines)


def test_a_waiting_run_of_the_kit_gets_its_turn_between_two_clients(clients, monkeypatch):
    slept = []
    monkeypatch.setattr(put_back.time, "sleep", slept.append)
    clients.first.passes("--all", between=7)
    assert slept == [7]
    assert put_back.BETWEEN > put_back.LOOK_EVERY


def test_a_pause_holds_every_clients_pass(clients):
    assert clients.first.put_back("--pause")[0] == 0
    code, lines, changes = clients.first.passes("--all")
    assert (code, changes, len(lines)) == (3, [], 2)
    assert all("paused" in line["reason"] for line in lines)


def test_a_server_with_no_client_is_couldnt_check(empty):
    code, [line], changes = empty.first.passes("--all")
    assert (code, changes) == (3, []) and "no client" in line["reason"]


def test_a_landlord_on_another_clients_apps_network_is_left_alone(clients):
    box = clients.landlord
    box.networks.add("sds-secondclient-apps")
    del box.files["/run/sds/coolify-token"]
    code, line, _ = clients.first.put_back()
    assert code == 1 and "another client's network" in line["reason"]
    assert "/run/sds/coolify-token" not in box.files


PASS = """import json, sys, time
from pathlib import Path
file, _, client = sys.argv[1:]
Path(file).write_text(client)
time.sleep(60 if client == "slow" else 0)
sys.exit(int(client[-1]))
"""


@pytest.mark.parametrize(
    ("client", "answer", "reason"),
    [
        ("a0", "passed", None),
        ("a1", "failed", None),
        ("a3", "couldn't check", None),
        ("a7", "couldn't check", "exit code 7"),
        ("slow", "couldn't check", "it was killed"),
    ],
)
def test_a_pass_is_a_process_of_its_own_that_never_outlives_its_time(
    tmp_path, monkeypatch, capsys, client, answer, reason
):
    script, file = tmp_path / "pass.py", tmp_path / "given"
    script.write_text(PASS)
    monkeypatch.setattr(put_back, "SCRIPT", script)
    monkeypatch.setattr(put_back, "ENDS_WITHIN", 2)
    assert put_back.in_a_process(client, file).value == answer
    assert file.read_text() == client
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(lines) == (reason is not None)
    assert all(reason in line["reason"] and line["client"] == client for line in lines)
