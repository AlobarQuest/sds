"""Rule 21, the reaper's part: work never waits silently on one client's launch. A pass goes on past
a container it can't remove, and a launch or a client whose lock is taken, logs each by its name,
and the next pass tries it again. An expired launch whose record is damaged is removed, and a
container that fails the reaper's own check is left and logged. While one client's container can't
be removed, or its record is damaged, a second client's ask is answered."""

import pytest

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.launches import CLIENT_LABEL, COMMIT_LABEL, EXPIRES_LABEL, KIND_LAUNCH, LABEL
from sds.landlord.left_images import reap_left_images
from sds.landlord.migrations import run_image, run_name
from sds.landlord.reaper import reap
from tests.landlord.conftest import COMMIT, log_lines, start_body, started
from tests.landlord.isolation.conftest import (
    answered_soon,
    failing_to_remove,
    held,
    labelled_as_the_landlords,
    start_for_b,
)


@pytest.fixture
def two_expired(landlord, docker):
    """An expired launch of client-a, and then one of client-b."""
    first = started(landlord, time_limit_s=60)
    assert start_for_b(landlord, time_limit_s=60) == 200
    [second] = set(docker.containers_) - {first}
    landlord.launches.now.move(61)
    return first, second


def logged_for(capfd, name):
    """The last line the landlord logged about `name`."""
    return [line for line in log_lines(capfd.readouterr()) if line.get("name") == name][-1]


def test_rule_21_a_container_that_cant_be_removed_is_logged_and_tried_again(
    landlord, docker, two_expired, capfd
):
    first, second = two_expired
    remove = docker.remove_container
    failing_to_remove(docker, first)
    assert reap(landlord.launches) == [second]
    line = logged_for(capfd, first)
    assert (line["event"], line["reason"]) == (
        "it can't be removed, so it's left for the next pass",
        "Docker answered 500 to DELETE /containers",
    )
    docker.remove_container = remove
    assert reap(landlord.launches) == [first]


@pytest.mark.parametrize("damaged", [b"made up, not JSON", b"\xff", b'{"client": "client-a"}'])
def test_rule_21_an_expired_launch_whose_record_is_damaged_is_removed_and_never_made_again(
    landlord, docker, two_expired, tmp_path, capfd, damaged
):
    first, second = two_expired
    (tmp_path / "state" / f"{first}.json").write_bytes(damaged)
    assert sorted(reap(landlord.launches)) == sorted([first, second])
    assert first not in docker.containers_ and first not in docker.networks_
    lines = [line for line in log_lines(capfd.readouterr()) if line.get("name") == first]
    assert any("record is damaged" in line["event"] and line["reason"] for line in lines)
    assert landlord.ask(START_PATH, start_body(time_limit_s=60))[0] == 410
    assert first not in docker.containers_


@pytest.mark.parametrize("wrong", ["name", "expiry"])
def test_rule_21_a_container_that_fails_the_reapers_check_is_left_and_logged(
    landlord, docker, tmp_path, capfd, wrong
):
    labels = {LABEL: KIND_LAUNCH, CLIENT_LABEL: "client-a"}
    if wrong == "name":
        name, event = "made-up-app", "it's labelled as the landlord's and isn't named so"
        labels[EXPIRES_LABEL] = "2026-12-15T19:00:00+00:00"
    else:
        name, event = "launch-" + "a" * 32, "its time limit can't be read"
    labelled_as_the_landlords(docker, name, labels)
    record = tmp_path / "state" / f"{name}.json"
    record.write_text("made up, not JSON")
    assert reap(landlord.launches) == []
    assert name in docker.containers_ and record.read_text() == "made up, not JSON"
    assert logged_for(capfd, name)["event"].startswith(event)


def test_rule_21_an_unexpected_error_is_logged_by_its_type_and_never_ends_the_pass(
    landlord, docker, two_expired, capfd
):
    first, second = two_expired
    remove = docker.remove_container

    def remove_container(name):
        if name == first:
            raise KeyError("zz-made-up-text")
        remove(name)

    docker.remove_container = remove_container
    assert reap(landlord.launches) == [second]
    line = logged_for(capfd, first)
    assert line["error"] == "KeyError" and "zz-made-up-text" not in str(line)


def test_rule_21_a_launch_whose_lock_is_taken_is_logged_and_tried_again(
    landlord, two_expired, capfd
):
    first, second = two_expired
    with held(landlord.launches.lock(first)):
        assert answered_soon(lambda: reap(landlord.launches)) == [second]
    assert logged_for(capfd, first)["event"] == "its lock is taken, so it's left for the next pass"
    assert reap(landlord.launches) == [first]


def test_rule_21_a_network_that_cant_be_removed_is_logged_and_the_pass_goes_on(
    landlord, docker, capfd
):
    expired = {LABEL: KIND_LAUNCH, EXPIRES_LABEL: "2026-12-15T19:00:00+00:00"}
    stuck, left = "launch-" + "a" * 32, "launch-" + "b" * 32
    docker.networks_ |= {stuck: ("10.240.8.0/28", expired), left: ("10.240.9.0/28", expired)}
    launch = started(landlord)
    docker.containers_[launch].networks.append(stuck)
    assert reap(landlord.launches) == [left]
    assert "Docker answered 403" in logged_for(capfd, stuck)["reason"]


def test_rule_21_the_image_pass_goes_on_past_a_client_whose_lock_is_taken(landlord, docker, capfd):
    images = {}
    for client in ("client-a", "client-b"):
        images[client] = run_image(run_name(client, "made-up-ask"), COMMIT)
        docker.images.add(images[client])
        docker.image_labels[images[client]] = {
            LABEL: "migration",
            CLIENT_LABEL: client,
            COMMIT_LABEL: COMMIT,
        }
    with held(landlord.launches.lock("client client-a")):
        given = answered_soon(lambda: reap_left_images(landlord.launches))
    assert given == [images["client-b"]]
    line = logged_for(capfd, images["client-a"])
    assert line["event"] == "its lock is taken, so it's left for the next pass"
    assert reap_left_images(landlord.launches) == [images["client-a"]]


def test_rule_21_an_ask_is_answered_while_another_clients_container_cant_be_removed(
    landlord, docker
):
    first = started(landlord, time_limit_s=60)
    failing_to_remove(docker, first)
    landlord.launches.now.move(61)
    assert reap(landlord.launches) == []
    assert answered_soon(lambda: start_for_b(landlord)) == 200
    assert first in docker.containers_


def test_rule_21_an_ask_is_answered_while_another_clients_record_is_damaged(
    landlord, docker, tmp_path
):
    first = started(landlord)
    record = tmp_path / "state" / f"{first}.json"
    record.write_text("made up, not JSON")
    assert answered_soon(lambda: start_for_b(landlord)) == 200
    assert len(docker.containers_) == 2
    assert record.read_text() == "made up, not JSON"
