"""The running release: each part against the newest approved one, what a part that can't be read
gives, and what the heartbeat and the log say."""

import pytest

from sds.checks.release_list import CHANGE_MANAGER, INSTANCE, LANDLORD
from tests.fakes.docker.conftest import FakeProxy
from tests.landlord.conftest import log_lines
from tests.landlord.running_release.conftest import (
    LANDLORDS,
    commit_of,
    digest_of,
    entry,
    note_of,
)


def reasons(capfd):
    """Why each pass logged that it didn't pass, with its answer."""
    lines = log_lines(capfd.readouterr())
    return [(e["answer"], e["reason"]) for e in lines if e["event"] == "the running release"]


def test_every_part_up_to_date_is_success_and_nothing_is_logged(world, capfd):
    capfd.readouterr()
    assert world.beat() == ("", "")
    assert log_lines(capfd.readouterr()) == []


@pytest.mark.parametrize(
    ("container", "image", "name"),
    [
        (LANDLORDS, LANDLORD, "the landlord"),
        ("client-a-instance", INSTANCE, "client-a's instance"),
        ("managerb1-20261222", CHANGE_MANAGER, "client-b's Change Manager"),
    ],
)
def test_one_part_behind_past_its_limit_fails_and_the_body_and_the_log_say_which(
    world, capfd, container, image, name
):
    world.runs(container, 7, image)
    capfd.readouterr()
    assert world.beat() == ("", "")
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["name"]) == ("a part doesn't run the approved release", name)
    assert (line["runs"], line["approved"]) == (digest_of(7, image), digest_of(1, image))
    signal, body = world.beat(25)
    assert signal == "fail"
    for said in (name, digest_of(7, image), digest_of(1, image), commit_of(1)):
        assert said in body
    assert ";" not in body, "the parts that match aren't named"
    assert reasons(capfd) == [("failed", body)]


def test_a_part_thats_brought_up_to_date_passes_and_counts_from_the_start_again(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    assert world.beat(25)[0] == "fail"
    world.runs(LANDLORDS, 1, LANDLORD)
    assert world.beat() == ("", "")
    world.runs(LANDLORDS, 7, LANDLORD)
    assert world.beat() == ("", "")


def test_going_back_to_an_earlier_release_is_a_new_entry(world):
    world.outside.listed = entry(1) + entry(2) + entry(1)
    assert world.beat(1)[0] == ""
    assert note_of(world)["behind"] == {} and note_of(world)["number"] == 3


def test_a_client_whose_name_begins_as_the_landlords_container_isnt_taken_for_it(world):
    for container in ("landlord-instance", "landlord-two-instance"):
        world.runs(container, 7, INSTANCE)
    assert world.beat() == ("", "")


def _image(name):
    return lambda world: world.docker.others.update(
        {"client-a-instance": FakeProxy({}, image=name)}
    )


def _gone(container):
    return lambda world: world.docker.others.pop(container)


def _second(world):
    world.runs("landlord-madeupservice2", 1, LANDLORD)


def _stopped(world):
    world.docker.others["client-a-instance"].running = False


def _damaged(world):
    path = world.folder / "state" / "created" / "client-a.client-a-change-manager.json"
    path.write_text("made up")


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (_gone("client-a-instance"), "client-a's instance: its container isn't running"),
        (_stopped, "client-a's instance: its container isn't running"),
        (_gone("managera1-20261222"), "client-a's Change Manager: the app has 0 running"),
        (_gone(LANDLORDS), "the landlord: 0 running containers"),
        (_second, "the landlord: 2 running containers"),
        (_image("registry.example.test/sds-instance:1"), "isn't named by a digest"),
        (_image("sha256:" + "0" * 64), "isn't named by a digest"),
        (_image(""), "isn't named by a digest"),
        (_damaged, "client-a's Change Manager: the landlord's record"),
        (lambda world: world.docker.failing.add("inspect"), "the landlord: Docker answered 500"),
        (lambda world: (world.folder / "clients.toml").unlink(), ""),
    ],
)
def test_a_part_that_cant_be_read_is_couldnt_check_and_nothing_is_sent(world, capfd, change, said):
    capfd.readouterr()
    change(world)
    if said:
        assert world.beat() is None
        [(answer, reason)] = reasons(capfd)
        assert answer == "couldn't check" and said in reason
    else:
        # The last good list stays in use.
        assert world.beat() == ("", "")


def test_with_no_list_of_clients_the_landlord_is_still_judged_and_what_began_is_kept(world, capfd):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.runs("client-a-instance", 7, INSTANCE)
    world.beat()
    for path in (world.folder / "clients.toml", world.folder / "state" / "last-good-clients.toml"):
        path.write_text("not toml [")
    signal, body = world.beat(25)
    assert signal == "fail" and "the landlord has run" in body and "the clients' parts: " in body
    assert set(note_of(world)["behind"]) == {"the landlord", "client-a's instance"}


def test_a_part_that_fails_is_said_beside_one_that_couldnt_be_read(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    del world.docker.others["client-b-instance"]
    signal, body = world.beat(25)
    assert signal == "fail"
    assert "the landlord has run" in body and "client-b's instance: " in body
