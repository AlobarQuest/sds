"""The client's record on the landlord's list: a run puts it there under Coolify's own uuid, once
its database is made, and never writes a list without it; and `--check` answers for it, and for
whether it can be backed up, with one of the three answers."""

import json
import os
import subprocess
import sys
import tomllib

import pytest
from kit import A_PERSONS_STEP, check, main
from kit_derived import read_settings
from kit_landlord import HEALTHS_ANSWER
from kit_record import BUCKETS_SETTING, NO_BUCKET
from kit_server import Ran

from sds.landlord.created import DATABASE, created_record
from tests.landlord.conftest import LIST
from tests.landlord.server_kit.conftest import (
    BUCKETS_CREDENTIAL,
    BUCKETS_FILE,
    CLIENTS_FILE,
    EXAMPLE,
    buckets_table,
)
from tests.landlord.server_kit.test_rule_20 import refused
from tests.landlord.server_kit.test_the_run import said

LISTED = "record on the landlord's list"
BACKUPS = "record's backups"
INSTANCE_NETWORK = "sds-testclient-instance"


def files_of(world):
    [landlord] = world.server.named("landlord-")
    return world.server.boxes[landlord].files


def record_of(files):
    """The client's record on the list in place, or None."""
    return tomllib.loads(files[CLIENTS_FILE][0].decode())["clients"]["testclient"].get("record")


def uuid_of(world):
    """Coolify's uuid of the record's database."""
    held = world.coolify.resources.items()
    [uuid] = [uuid for uuid, each in held if each["name"] == "testclient-record"]
    return uuid


def put(files, path, data):
    files[path] = (data, 0o600, (0, 0))


def checked(world, capsys):
    """`--check`'s exit code, and its lines by their step."""
    world.server.changes.clear()
    capsys.readouterr()
    code = check(world.fresh())
    assert world.server.changes == []
    return code, {line.get("step", line.get("plan")): line for line in said(capsys)}


def test_a_first_run_lists_the_record_and_a_second_changes_nothing(world):
    assert world.run()[0] == 0
    wanted = {"name": "testclient-record", "uuid": uuid_of(world)}
    wanted |= {"database": "sds_record", "role": "sds_running"}
    assert record_of(files_of(world)) == wanted
    assert world.run()[2] == []


def test_a_record_an_older_kits_list_leaves_out_is_put_on_it(world):
    world.run()
    files = files_of(world)
    listed = files[CLIENTS_FILE]
    without = [line.split(", ", 1) for line in listed[0].decode().splitlines()]
    assert len(without) == 1
    text = listed[0].decode()
    start = text.index('"record" = {')
    put(files, CLIENTS_FILE, (text[:start] + text[text.index("}, ", start) + 3 :]).encode())
    assert record_of(files) is None
    code, lines, changes = world.run()
    assert (code, lines[-1]["changed"]) == (0, ["landlord's list"])
    assert (len(changes), files[CLIENTS_FILE][0]) == (1, listed[0])


@pytest.mark.parametrize("stopped", ["no database", "no roles", "list refused", "migrate"])
def test_a_run_stopped_partway_never_lists_the_client_without_its_record(
    world, monkeypatch, stopped
):
    lists = []
    change = world.server._change_list
    monkeypatch.setattr(
        world.server, "_change_list", lambda name, given: lists.append(given) or change(name, given)
    )
    with monkeypatch.context() as broken:
        if stopped == "no database":
            broken.setattr(world.coolify, "_make", _refuses(world.coolify._make, "postgresqls"))
        elif stopped == "no roles":
            broken.setattr(world.server, "_psql", lambda *given: Ran(1, ""))
        elif stopped == "list refused":
            broken.setattr(world.server, "_change_list", lambda name, given: Ran(3, ""))
        else:
            broken.setattr(world.server, "_migrate", lambda _: Ran(3, ""))
        assert world.run()[0] in (1, 3)
    assert stopped != "no database" or lists == []
    assert world.run()[0] == 0
    assert record_of(files_of(world))["uuid"] == uuid_of(world)
    assert lists and all(b'"record" = {' in each for each in lists)
    assert world.run()[2] == []


def _refuses(make, refused):
    """Coolify's make, but for one kind."""

    def made(kind, given):
        if kind == refused:
            raise OSError("made up")
        return make(kind, given)

    return made


def test_a_change_to_the_settings_keeps_the_record_on_every_list_written(
    world, changed_settings, monkeypatch
):
    world.run()
    before = record_of(files_of(world))
    hosts = '["member.example.test", "other.example.test"]'
    path = changed_settings(('app_hosts = ["member.example.test"]', f"app_hosts = {hosts}"))
    world.kit.settings = read_settings(path)
    lists = []
    change = world.server._change_list
    monkeypatch.setattr(
        world.server, "_change_list", lambda name, given: lists.append(given) or change(name, given)
    )
    # What the settings take away is off the list, even when the record then stops the run.
    with monkeypatch.context() as broken:
        broken.setattr(world.server, "_psql", lambda *given: Ran(1, ""))
        code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "record")
    assert (len(lists), record_of(files_of(world))) == (1, before)
    assert world.run()[0] == 0
    assert (len(lists), record_of(files_of(world))) == (1, before)


def test_a_record_the_landlord_created_something_as_stops_the_run_by_its_key(world):
    world.server.created["testclient-record"] = created_record(
        "testclient", DATABASE, "made-up-1", 1, 1
    )
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "landlord's list")
    assert "clients.testclient.record.name: " in lines[-2]["reason"]
    assert CLIENTS_FILE not in files_of(world)


def test_a_repository_named_as_the_record_is_refused_before_anything_is_made(changed_settings):
    named = ("[client.repositories.testclient-member]", "[client.repositories.testclient-record]")
    [problem] = refused(changed_settings(named))
    assert problem.startswith("client: clients.testclient.record.name: ")


def test_the_check_says_what_a_run_puts_on_the_list_and_passes_once_its_there(world, capsys):
    world.run()
    world.put_back()
    code, lines = checked(world, capsys)
    plan = lines["landlord's list"]["record"]
    assert (plan["name"], plan["database"]) == ("testclient-record", "sds_record")
    assert "Coolify" in plan["uuid"]
    assert (code, lines[LISTED]["answer"], lines[BACKUPS]["answer"]) == (0, "passed", "passed")


def test_the_check_before_any_run_says_the_plan_and_couldnt_check_the_rest(world, capsys):
    code, lines = checked(world, capsys)
    assert lines["landlord's list"]["record"]["name"] == "testclient-record"
    # The put-back timer isn't there, which is failed.
    assert code == 1
    assert {lines[each]["answer"] for each in (LISTED, BACKUPS)} == {"couldn't check"}


def no_list(world, files):
    del files[CLIENTS_FILE]


def no_record(world, files):
    put(files, CLIENTS_FILE, b"[clients.testclient]\n")


def another_database(world, files):
    put(files, CLIENTS_FILE, files[CLIENTS_FILE][0].replace(b'"sds_record"', b'"another"'))


def another_uuid(world, files):
    boxes = world.server.boxes
    boxes["otheruuid1"] = boxes["testclient-instance"]
    listed = files[CLIENTS_FILE][0]
    put(files, CLIENTS_FILE, listed.replace(uuid_of(world).encode(), b"otheruuid1"))


def a_clash(world, files):
    world.server.created["made-up"] = created_record("gone", DATABASE, uuid_of(world), 1, 1)


def no_container(world, files):
    del world.server.boxes[uuid_of(world)]


def no_health(world, files):
    world.server.failing.add("health")


def unreadable(world, files):
    world.server.failing.add(f"read {CLIENTS_FILE}")


@pytest.mark.parametrize(
    ("breaks", "answer", "reason"),
    [
        (no_list, "failed", "no list"),
        (no_record, "failed", "doesn't name"),
        (another_database, "failed", "database"),
        (another_uuid, "failed", "uuid"),
        (a_clash, "failed", "bad"),
        (no_container, "couldn't check", "uuid"),
        (no_health, "couldn't check", "Docker answered 500"),
        (unreadable, "couldn't check", "Docker answered 500"),
    ],
)
def test_the_check_of_the_records_entry_never_passes_what_it_cant_show(
    world, capsys, breaks, answer, reason
):
    world.run()
    breaks(world, files_of(world))
    code, lines = checked(world, capsys)
    assert (lines[LISTED]["answer"], code) == (answer, 1 if answer == "failed" else 3)
    assert reason in lines[LISTED]["reason"]


def no_buckets_file(world, files):
    del files[BUCKETS_FILE]


def another_clients_bucket(world, files):
    put(files, BUCKETS_FILE, buckets_table("somebody-else"))


def no_credential(world, files):
    del files[BUCKETS_CREDENTIAL]


def buckets_not_toml(world, files):
    put(files, BUCKETS_FILE, b"not toml [")


def another_users_credential(world, files):
    put(files, BUCKETS_CREDENTIAL, b"made up")


def buckets_unreadable(world, files):
    world.server.failing.add("buckets")


@pytest.mark.parametrize(
    ("breaks", "answer"),
    [
        (no_buckets_file, "failed"),
        (another_clients_bucket, "failed"),
        (no_credential, "failed"),
        (buckets_not_toml, "couldn't check"),
        (another_users_credential, "couldn't check"),
        (buckets_unreadable, "couldn't check"),
    ],
)
def test_a_record_with_nowhere_to_be_backed_up_is_never_fine(world, capsys, breaks, answer):
    world.run()
    breaks(world, files_of(world))
    code, lines, changes = world.run()
    # What's missing is a person's to make; what couldn't be read says why.
    assert (code, changes) == (A_PERSONS_STEP if answer == "failed" else 3, [])
    assert (lines[-1]["at"], lines[-1]["answer"]) == (BACKUPS, "couldn't check")
    code, lines = checked(world, capsys)
    assert (lines[BACKUPS]["answer"], code) == (answer, 1 if answer == "failed" else 3)


@pytest.mark.parametrize("answered", ["", "\n", '{"answer": "another"}', "[]"])
def test_a_landlord_that_doesnt_say_whether_theres_a_bucket_is_couldnt_check(
    world, monkeypatch, answered
):
    monkeypatch.setattr(world.server, "_no_bucket", lambda box, client: answered)
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, BACKUPS)
    assert "didn't say" in lines[-2]["reason"]


def test_a_client_with_no_backups_set_has_everything_made_and_is_told_its_record_has_none(
    world, capsys
):
    world.kit.settings = read_settings(EXAMPLE)
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (A_PERSONS_STEP, BACKUPS)
    assert "testclient-record can't be backed up" in lines[-2]["reason"]
    # The Warden's stop still holds, and a person is told that too.
    assert "bucket" in lines[-2]["person"] and "Warden's stop" in lines[-2]["person"]
    assert world.server.boxes["testclient-instance"].running
    code, _, changes = world.run()
    assert (code, changes) == (A_PERSONS_STEP, [])
    code, lines = checked(world, capsys)
    assert (code, lines[BACKUPS]["answer"]) == (1, "failed")
    assert "can't be backed up" in lines[BACKUPS]["reason"]


def test_the_check_asks_the_running_landlord_and_not_the_settings_file(world, capsys):
    settings = world.kit.settings
    world.kit.settings = read_settings(EXAMPLE)
    world.run()
    # Backups are set in the file, and no run has started the landlord on them yet.
    world.kit.settings = settings
    code, lines = checked(world, capsys)
    assert (code, lines[BACKUPS]["answer"]) == (1, "failed")


@pytest.mark.parametrize(
    ("breaks", "answer", "reason"),
    [
        (None, "passed", ""),
        ("no setting", "failed", "the landlord has no backups set"),
        ("no file", "failed", "the buckets file isn't there"),
        ("no client", "failed", "the buckets file gives the client no bucket"),
        ("no credential", "failed", "the client's R2 credential isn't there"),
        ("file unreadable", "couldn't check", "the buckets file can't be read: PermissionError"),
        ("file in a file", "couldn't check", "the buckets file can't be read: NotADirectoryError"),
        ("file not toml", "couldn't check", "the buckets file can't be read: TOMLDecodeError"),
        ("credential others read", "couldn't check", "the client's R2 credential couldn't be read"),
        (
            "credential unreadable",
            "couldn't check",
            "the client's R2 credential couldn't be read",
        ),
        ("credential misshapen", "couldn't check", "the client's R2 credential isn't of its shape"),
    ],
)
def test_the_backups_script_says_by_the_landlords_own_readers_why_theres_no_bucket(
    tmp_path, breaks, answer, reason
):
    credential, buckets = tmp_path / "credential", tmp_path / "buckets.toml"
    value = f"{'a' * 32}:{'b' * 32}"
    if breaks != "no credential":
        credential.write_text("made up" if breaks == "credential misshapen" else value)
        modes = {"credential others read": 0o444, "credential unreadable": 0}
        credential.chmod(modes.get(breaks, 0o400))
    client = "somebody-else" if breaks == "no client" else "testclient"
    if breaks != "no file":
        text = buckets_table(client).decode().replace(BUCKETS_CREDENTIAL, str(credential))
        buckets.write_text("not toml [" if breaks == "file not toml" else text)
        buckets.chmod(0 if breaks == "file unreadable" else 0o400)
    path = buckets / "below" if breaks == "file in a file" else buckets
    environment = {BUCKETS_SETTING: "" if breaks == "no setting" else str(path)}
    ran = subprocess.run(
        [sys.executable, "-c", NO_BUCKET, "testclient"],
        env=os.environ | environment,
        capture_output=True,
    )
    assert ran.returncode == 0
    assert json.loads(ran.stdout) == {"answer": answer, "reason": reason}
    assert value.encode() not in ran.stdout + ran.stderr


def test_the_command_checks_the_records_entry(world, changed_settings, capsys, tmp_path):
    lock = tmp_path / "lock"
    arguments = ["--check", str(changed_settings())]
    assert main(arguments, kit_for=lambda _: world.fresh(), user=lambda: 0, lock=lock) == 1
    assert LISTED in {line.get("step") for line in said(capsys)}


@pytest.mark.parametrize(("listed", "answer"), [(LIST, "passed"), ("not toml [", "failed")])
def test_the_checks_script_reads_the_lists_answer_from_a_real_landlords_health(
    landlord, listed, answer
):
    # The firewall's probe hasn't run here, so the health is a 503 either way.
    landlord.paths["clients"].write_text(listed)
    address = f"http://127.0.0.1:{landlord.port}/health/ready"
    ran = subprocess.run(
        [sys.executable, "-c", HEALTHS_ANSWER, address, "list"], capture_output=True
    )
    assert (ran.returncode, ran.stdout.decode().strip()) == (0, answer)
