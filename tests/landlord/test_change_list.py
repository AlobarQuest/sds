"""The command that changes the landlord's list: it checks the new list whole, beside the landlord's
records of what it created, and swaps it in only when all of it is good. It names each problem by
its key and prints no value."""

import fcntl
import json
import os
import stat
import subprocess
import sys
import threading

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.change_list import main
from sds.landlord.client_list import LOCK
from sds.landlord.created import APP, created_record
from sds.landlord.journal import Journal
from tests.landlord.conftest import LIST, log_lines, record_table
from tests.landlord.test_settings import GOOD

TWO_PROBLEMS = LIST.replace("installation = 202", 'installation = "Zz-Marker"').replace(
    "[clients.client-a.apps]", "[clients.client-a.aps]"
)


@pytest.fixture
def given(landlord):
    """The running landlord's own settings."""
    path = landlord.paths["clients"]
    state = str(path.parent / "state")
    return GOOD | {"SDS_LANDLORD_CLIENTS": str(path), "SDS_LANDLORD_STATE": state}


def said(capfd):
    [line] = log_lines(capfd.readouterr())
    return line


def test_a_good_list_is_in_use_at_the_next_ask_and_again_changes_nothing(landlord, given, capfd):
    new = LIST.replace("client-a.repositories.a-web", "client-a.repositories.a-renamed").encode()
    assert main(given, new) == 0
    assert (said(capfd)["answer"], landlord.paths["clients"].read_bytes()) == ("passed", new)
    assert stat.S_IMODE(landlord.paths["clients"].stat().st_mode) == 0o600
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-renamed"})[0] == 200
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 403
    capfd.readouterr()
    assert main(given, new) == 0
    assert said(capfd)["changed"] is False


def test_a_bad_list_changes_nothing_and_each_problem_is_named_by_key_alone(landlord, given, capfd):
    before = landlord.paths["clients"].stat()
    assert main(given, TWO_PROBLEMS.encode()) == 1
    line = said(capfd)
    assert line["answer"] == "failed"
    assert {each.partition(":")[0] for each in line["problems"]} == {
        "clients.client-a.aps",
        "clients.client-b.repositories.b-web.installation",
    }
    assert "Zz-Marker" not in json.dumps(line)
    after = landlord.paths["clients"].stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_the_landlords_records_are_counted(landlord, given, capfd):
    record = created_record("client-a", APP, "madeearlier1", 1, 1)
    landlord.launches.journal.write_created("made-earlier", record)
    assert main(given, LIST.replace("appuuidb1", "madeearlier1").encode()) == 1
    [problem] = said(capfd)["problems"]
    assert "the landlord's record of made-earlier, for client-a" in problem
    assert landlord.paths["clients"].read_text() == LIST


@pytest.mark.parametrize(
    ("name", "uuid", "key"),
    [("client-a-record", "madeearlier1", "name"), ("made-earlier", "recorduuida1", "uuid")],
)
def test_a_list_whose_record_is_what_the_landlord_created_is_refused_by_its_key(
    landlord, given, capfd, name, uuid, key
):
    landlord.launches.journal.write_created(name, created_record("client-b", APP, uuid, 1, 1))
    assert main(given, (LIST + record_table()).encode()) == 1
    [problem] = said(capfd)["problems"]
    assert problem.startswith(f"clients.client-a.record.{key}: ")
    assert f"the landlord's record of {name}, for client-b" in problem
    assert landlord.paths["clients"].read_text() == LIST


@pytest.mark.parametrize("broken", ["records", "settings", "folder"])
def test_what_it_cant_check_or_write_changes_nothing(landlord, given, capfd, tmp_path, broken):
    if broken == "records":
        Journal(tmp_path / "state").write_created("made-earlier", {"client": "client-a"})
    elif broken == "settings":
        given["SDS_LANDLORD_PROBE_PORT"] = "Zz-Marker"
    else:
        given["SDS_LANDLORD_CLIENTS"] = str(tmp_path / "no-such-folder" / "clients.toml")
    assert main(given, LIST.replace("appuuidb1", "appuuidb2").encode()) == 3
    line = said(capfd)
    assert line["answer"] == "couldn't check"
    assert line["problems"] and "Zz-Marker" not in json.dumps(line)
    assert landlord.paths["clients"].read_text() == LIST


def test_a_reader_sees_the_old_list_or_the_new_one_and_never_a_part(landlord, given):
    path = landlord.paths["clients"]
    padding = "# made up\n" * 20_000
    lists = [LIST.encode() + padding.encode(), LIST.encode() + b"\n" + padding.encode()]
    assert main(given, lists[0]) == 0
    seen, stop = set(), threading.Event()

    def reads():
        while not stop.is_set():
            seen.add(path.read_bytes())

    reader = threading.Thread(target=reads)
    reader.start()
    for number in range(40):
        assert main(given, lists[number % 2]) == 0
    stop.set()
    reader.join(timeout=10)
    assert seen and seen <= set(lists)


def test_a_change_waits_for_the_landlords_own_look_at_the_list(landlord, given, tmp_path):
    new = LIST.replace("appuuidb1", "appuuidb2").encode()
    with (tmp_path / "state" / LOCK).open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        change = threading.Thread(target=main, args=(given, new))
        change.start()
        change.join(timeout=0.3)
        assert change.is_alive() and landlord.paths["clients"].read_text() == LIST
    change.join(timeout=10)
    assert landlord.paths["clients"].read_bytes() == new


def test_it_runs_as_a_command_with_the_list_on_its_standard_input(landlord, given):
    command = [sys.executable, "-m", "sds.landlord.change_list"]
    ran = subprocess.run(command, input=b"not toml [", env=os.environ | given, capture_output=True)
    assert ran.returncode == 1
    assert json.loads(ran.stdout)["problems"] == ["the list isn't TOML: TOMLDecodeError"]
    new = LIST.replace("appuuidb1", "appuuidb2").encode()
    ran = subprocess.run(command, input=new, env=os.environ | given, capture_output=True)
    assert (ran.returncode, landlord.paths["clients"].read_bytes()) == (0, new)
