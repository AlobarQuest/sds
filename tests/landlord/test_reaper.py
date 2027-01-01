"""The time limit (D-163): a launch past its expiry is removed, found by the landlord's own labels,
even by a landlord started after it, and is gone from then on."""

import threading

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.identity_and_secrets.landlord_launch_run import RUN_PATH
from sds.landlord.launch_network import CONTROL_NETWORK
from sds.landlord.launches import CLIENT_LABEL, EXPIRES_LABEL, KIND_LAUNCH, KIND_PROOF, LABEL
from sds.landlord.reaper import reap, reap_every
from sds.landlord.vendors import NewContainer
from tests.landlord.conftest import PINNED_IMAGE, fake_launches, log_lines, start_body, started


def test_an_expired_launch_is_reaped_and_is_gone_from_then_on(landlord, docker):
    launch = started(landlord, time_limit_s=60)
    landlord.launches.now.move(59)
    assert reap(landlord.launches) == []
    landlord.launches.now.move(1)
    assert reap(landlord.launches) == [launch]
    assert launch not in docker.containers_ and launch not in docker.networks_
    status, body = landlord.ask(
        RUN_PATH, {"launch": launch, "step": 1, "command": ["x"], "time_limit_s": 1}
    )
    assert (status, body) == (410, b'{"launch": "' + launch.encode() + b'"}')
    assert landlord.ask(START_PATH, start_body(time_limit_s=60))[0] == 410


def test_an_expired_launch_an_ask_finds_first_is_removed_then(landlord, docker):
    launch = started(landlord, time_limit_s=60)
    landlord.launches.now.move(61)
    assert (
        landlord.ask(RUN_PATH, {"launch": launch, "step": 1, "command": ["x"], "time_limit_s": 1})[
            0
        ]
        == 410
    )
    assert launch not in docker.containers_


def test_a_landlord_started_later_reaps_by_the_labels_alone(landlord, docker, tmp_path):
    launch = started(landlord, time_limit_s=60)
    restarted = fake_launches(tmp_path, docker=docker, code=landlord.launches.code)
    restarted.now.move(120)
    assert reap(restarted) == [launch]
    assert docker.containers_ == {}


def test_only_the_landlords_own_expired_containers_and_networks_are_reaped(landlord, docker):
    standing = started(landlord, time_limit_s=600)
    docker.networks_["someone-elses"] = ("172.30.0.0/24", {})
    left_behind = "launch-" + "e" * 32
    docker.networks_[left_behind] = (
        "10.240.9.0/28",
        {LABEL: KIND_LAUNCH, EXPIRES_LABEL: "2026-12-15T19:00:00+00:00"},
    )
    docker.networks_["someone-elses-app"] = ("172.31.0.0/24", {})
    probe = "probe-launch-" + "f" * 32
    docker.create_container(
        probe,
        NewContainer(
            "i@sha256:" + "0" * 64,
            ("x",),
            {LABEL: "probe", EXPIRES_LABEL: "2026-12-15T19:59:00+00:00"},
            "someone-elses",
            1,
            1,
            "/",
        ),
    )
    docker.create_container(
        "not-the-landlords",
        NewContainer(
            "i@sha256:" + "0" * 64, ("x",), {CLIENT_LABEL: "client-a"}, "someone-elses", 1, 1, "/"
        ),
    )
    assert sorted(reap(landlord.launches)) == sorted([left_behind, probe])
    assert set(docker.containers_) == {standing, "not-the-landlords"}
    assert set(docker.networks_) == {standing, "someone-elses", "someone-elses-app"}


def test_a_backups_proof_a_killed_command_left_is_reaped_at_its_time_limit(landlord, docker):
    left, other = "proof-" + "a" * 32, "proof-of-something-else"
    labels = {LABEL: KIND_PROOF, EXPIRES_LABEL: "2026-12-15T20:01:00+00:00"}
    for name in (left, other):
        docker.create_container(
            name, NewContainer(PINNED_IMAGE, ("x",), labels, CONTROL_NETWORK, 1, 1, "/")
        )
    assert reap(landlord.launches) == []
    landlord.launches.now.move(60)
    assert reap(landlord.launches) == [left]
    assert set(docker.containers_) == {other}


def test_an_error_in_a_pass_is_logged_and_never_ends_the_reaper(landlord, capfd):
    def broken(label):
        raise KeyError("made-up")

    landlord.launches.docker.containers = broken
    stop = threading.Event()
    stop.set()
    reap_every(landlord.launches, landlord.hosting, stop)
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["error"]) == ("a pass of the reaper failed", "KeyError")
