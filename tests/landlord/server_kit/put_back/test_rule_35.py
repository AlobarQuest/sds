"""Rule 35: the Warden's stop has one home on the server, so replacing a container never undoes it.
The stricter of the server's and the container's holds in both, and only a person clears it."""

import json
import threading

import pytest
from kit_lock import held
from wardens_stop import main

from tests.landlord.server_kit.put_back.test_rule_21 import INSTANCE

STOP = "/run/sds/wardens-stop"


def kept(world):
    return world.kit.root / "opt/sds/testclient/wardens-stop"


def in_the_container(world):
    return world.server.boxes[INSTANCE].files[STOP][0]


def test_rule_35_a_stop_set_just_before_a_replacement_still_holds_after_it(whole):
    assert in_the_container(whole) == b"clear\n"
    assert whole.person_says("stop") == 0
    whole.redeploy(INSTANCE)
    assert whole.put_back()[0] == 0
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"


def test_rule_35_a_clear_a_person_gave_goes_into_a_new_container(whole):
    whole.redeploy(INSTANCE)
    assert whole.put_back()[0] == 0
    assert in_the_container(whole) == b"clear\n"


@pytest.mark.parametrize("text", [b"stop\n", b"stop", b"", b"cleared\n", b"\xff"])
def test_rule_35_whatever_isnt_clear_in_the_container_stops_both(whole, text):
    whole.server.boxes[INSTANCE].files[STOP] = (text, 0o400, (1, 1))
    assert whole.put_back()[0] == 0
    assert in_the_container(whole).strip() == b"stop"
    assert kept(whole).read_bytes() == b"stop\n"


def missing(path):
    path.unlink()


def unknown(path):
    path.write_text("made up\n")


def others_can_write_it(path):
    path.chmod(0o666)


def a_link(path):
    path.rename(path.with_name("elsewhere"))
    path.symlink_to("elsewhere")


@pytest.mark.parametrize("change", [missing, unknown, others_can_write_it, a_link])
def test_rule_35_whatever_isnt_clear_on_the_server_stops_both(whole, change):
    change(kept(whole))
    code, line, changes = whole.put_back()
    assert (code, line["put_back"]) == (0, ["the Warden's stop"])
    assert in_the_container(whole) == b"stop\n"
    assert whole.put_back()[2] == []
    assert changes == [f"write {INSTANCE} {STOP}"]


def test_rule_35_the_servers_file_is_its_owners_alone(whole):
    assert kept(whole).stat().st_mode & 0o777 == 0o600


def test_rule_35_no_pass_and_no_run_clears_a_stop(whole):
    whole.person_says("stop")
    for _ in range(2):
        whole.put_back()
        whole.run()
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"
    assert whole.person_says("clear") == 0
    assert in_the_container(whole) == kept(whole).read_bytes() == b"clear\n"


def test_rule_35_an_instance_whose_stop_cant_be_settled_is_given_nothing(whole):
    box = whole.redeploy(INSTANCE)
    whole.server.failing.add(f"write {STOP}")
    code, line, _ = whole.put_back()
    assert code == 3 and "the Warden's stop: " in line["reason"]
    assert box.files == {} and not box.running


def test_rule_35_a_stop_that_cant_reach_the_container_is_kept_on_the_server_and_said(whole):
    whole.server.failing.add(f"write {STOP}")
    assert whole.person_says("stop") == 3
    assert whole.said["switch"] == "stop" and kept(whole).read_bytes() == b"stop\n"
    whole.server.failing.clear()
    whole.put_back()
    assert in_the_container(whole) == b"stop\n"


def test_rule_35_a_stop_with_no_container_is_what_its_next_one_gets(whole):
    del whole.server.boxes[INSTANCE]
    assert whole.person_says("stop") == 0
    assert "next one" in whole.said["container"]
    whole.redeploy(INSTANCE)
    whole.put_back()
    assert in_the_container(whole) == b"stop\n"


def test_rule_35_nothing_that_holds_the_turn_holds_up_a_stop(whole, monkeypatch):
    monkeypatch.setattr("kit_stop.STOPS_WAIT", 0)
    with held(kept(whole).with_name("wardens-stop.lock")):
        assert whole.person_says("stop") == 0
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"


def test_rule_35_a_clear_waits_its_turn(whole, monkeypatch):
    whole.person_says("stop")
    monkeypatch.setattr("kit_stop.OTHERS_WAIT", 0)
    with held(kept(whole).with_name("wardens-stop.lock")):
        assert whole.person_says("clear") == 3
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"


def test_rule_35_a_stop_that_comes_while_a_pass_writes_a_clear_wins(whole):
    """The pass has read the server's clear for a new container and hasn't written it yet."""
    whole.redeploy(INSTANCE)
    write, writes = whole.server.write_file, threading.Event()
    stopping = threading.Thread(
        target=main, args=(["stop", "testclient"], whole.server, whole.kit.root, 0)
    )

    def slow(name, folder, file, *rest):
        if file == "wardens-stop" and not writes.is_set():
            writes.set()
            stopping.start()
            stopping.join(0.2)
        write(name, folder, file, *rest)

    whole.server.write_file = slow
    whole.fresh_switch().settle()
    stopping.join(20)
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"


@pytest.mark.parametrize("name", ["nobody", "..", "testclient/../testclient"])
def test_rule_35_a_name_that_isnt_a_client_here_is_failed_and_never_taken_as_stopped(
    whole, capsys, name
):
    capsys.readouterr()
    assert main(["stop", name], whole.server, whole.kit.root, 0) == 1
    assert json.loads(capsys.readouterr().out)["answer"] == "failed"
    assert in_the_container(whole) == b"clear\n"


def test_rule_35_only_root_changes_it(whole, capsys):
    assert main(["clear", "testclient"], whole.server, whole.kit.root, 1000) == 3


@pytest.mark.parametrize("word", ["clear", "a pass"])
def test_rule_35_a_stop_that_couldnt_wait_its_turn_wins_over_a_clear_that_lands_after_it(
    whole, monkeypatch, word
):
    whole.redeploy(INSTANCE)
    monkeypatch.setattr("kit_stop.STOPS_WAIT", 0)
    write, stops = whole.server.write_file, []

    def late(name, folder, file, *rest):
        if file == "wardens-stop" and not stops:
            stops.append(file)
            assert main(["stop", "testclient"], whole.server, whole.kit.root, 0) == 0
        write(name, folder, file, *rest)

    whole.server.write_file = late
    switch = whole.fresh_switch()
    switch.clear() if word == "clear" else switch.settle()
    assert stops and in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"


def test_rule_35_a_stop_the_server_cant_keep_still_stops_the_container_and_is_said(
    whole, monkeypatch, capsys
):
    def full(path, data):
        raise OSError("made up")

    monkeypatch.setattr("kit_stop.replace_file", full)
    assert main(["stop", "testclient"], whole.server, whole.kit.root, 0) == 3
    line = json.loads(capsys.readouterr().out)
    assert in_the_container(whole) == b"stop\n"
    assert line["switch"] == "clear" and "couldn't be written" in line["reason"]


def test_rule_35_a_stop_with_no_lock_file_to_take_still_stops_both(whole):
    turn = kept(whole).with_name("wardens-stop.lock")
    turn.unlink(missing_ok=True)
    turn.mkdir()
    assert whole.person_says("stop") == 0
    assert in_the_container(whole) == kept(whole).read_bytes() == b"stop\n"
