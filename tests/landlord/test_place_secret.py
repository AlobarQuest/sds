"""Placing one secret (D-168): the value as a read-only file at `/run/sds/<name>` in the one running
container of an app on the asking client's list, readable only by its user, and never echoed."""

import io
import stat
import tarfile

import pytest

from sds.identity_and_secrets.landlord_place import (
    NEVER_PLACED,
    PLACE_PATH,
    Place,
    place_answer_from,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.landlord.place_secret import NO_ID
from sds.landlord.vendors import NewContainer
from tests.landlord.conftest import PINNED_IMAGE, log_lines, made_up_token

VALUE = "made-up-value-" + made_up_token()


def app_container(docker, name="appuuida1-123456789012"):
    docker.networks_.setdefault("client-a-apps", ("172.30.0.0/24", {}))
    docker.create_container(
        name, NewContainer(PINNED_IMAGE, ("app",), {}, "client-a-apps", 1, 1, "/")
    )
    return docker.containers_[name].root


def ask(name="change-manager-credential", value=VALUE, resource="a-web-app"):
    return {"resource": resource, "name": name, "value": value}


def test_a_value_is_placed_read_only_for_the_owner_and_never_echoed(landlord, docker):
    root = app_container(docker)
    (root / "run").mkdir(mode=0o751)
    run_mode = stat.S_IMODE((root / "run").stat().st_mode)
    status, body = landlord.ask(PLACE_PATH, ask())
    answer = place_answer_from(status, body, "a-web-app", "change-manager-credential")
    assert answer.answer is Place.PLACED
    assert VALUE.encode() not in body
    placed = root / "run/sds/change-manager-credential"
    assert placed.read_text() == VALUE
    assert stat.S_IMODE(placed.stat().st_mode) == 0o400
    assert stat.S_IMODE((root / "run/sds").stat().st_mode) == 0o700
    assert stat.S_IMODE((root / "run").stat().st_mode) == run_mode


def test_the_placed_folder_and_file_are_owned_by_the_containers_process_user(landlord, docker):
    app_container(docker)
    docker.process_user = (1000, 1001)
    assert landlord.ask(PLACE_PATH, ask())[0] == 200
    assert docker.kept_owners == [True]
    with tarfile.open(fileobj=io.BytesIO(docker.put[0])) as tar:
        owners = {member.name: (member.uid, member.gid) for member in tar.getmembers()}
    assert owners == {"sds": (1000, 1001), "sds/change-manager-credential": (1000, 1001)}
    assert docker.executed == [
        ("appuuida1-123456789012", ("id", "-u")),
        ("appuuida1-123456789012", ("id", "-g")),
    ]


def unresolved_gid(root, arguments):
    return (0, b"1000\n") if arguments == ["-u"] else (1, b"")


@pytest.mark.parametrize(
    "id_program",
    [
        lambda root, arguments: (1, b"id: no such user\n"),
        lambda root, arguments: (1, b"1000\n"),
        lambda root, arguments: (0, b"app\n"),
        lambda root, arguments: (0, b"-1\n"),
        lambda root, arguments: (0, b""),
        lambda root, arguments: (0, b"4294967295\n"),
        lambda root, arguments: (0, b" " * 64 + b"1000\n"),
        unresolved_gid,
    ],
)
def test_a_process_user_that_cant_be_resolved_is_couldnt_check(landlord, docker, id_program):
    root = app_container(docker)
    docker.programs["id"] = id_program
    assert landlord.ask(PLACE_PATH, ask()) == (503, b"")
    assert docker.put == []
    assert not (root / "run/sds").exists()


@pytest.mark.parametrize("code", [126, 127])
def test_an_image_with_no_id_program_is_refused_with_its_reason_and_places_nothing(
    landlord, docker, capfd, code
):
    root = app_container(docker)
    docker.programs["id"] = lambda root, arguments: (code, b"made-up: id: not found\n")
    status, body = landlord.ask(PLACE_PATH, ask())
    answer = place_answer_from(status, body, "a-web-app", "change-manager-credential")
    assert answer.answer is Place.REFUSED
    assert answer.refusal is Refusal.NO_ID_PROGRAM
    [line] = log_lines(capfd.readouterr())
    assert line["reason"] == NO_ID
    assert docker.put == []
    assert not (root / "run/sds").exists()
    assert [command for _, command in docker.executed] == [("id", "-u")]


def test_placing_again_replaces_the_value(landlord, docker):
    root = app_container(docker)
    landlord.ask(PLACE_PATH, ask(value="first-made-up"))
    assert landlord.ask(PLACE_PATH, ask(value="second-made-up"))[0] == 200
    assert (root / "run/sds/change-manager-credential").read_text() == "second-made-up"


def test_a_preview_container_isnt_the_app(landlord, docker):
    app_container(docker, "appuuida1-pr-7")
    assert landlord.ask(PLACE_PATH, ask()) == (503, b"")


def test_an_app_with_two_running_containers_is_couldnt_check(landlord, docker):
    app_container(docker, "appuuida1-1")
    app_container(docker, "appuuida1-2")
    assert landlord.ask(PLACE_PATH, ask()) == (503, b"")


@pytest.mark.parametrize(
    "body",
    [
        ask(name="Not-A-Name"),
        ask(name="../escape"),
        ask(name="x" * 64),
        ask(value="  "),
        ask(value="x" * 4097),
        ask() | {"extra": "x"},
    ],
)
def test_a_name_or_value_not_of_the_contracts_shape_is_400(landlord, docker, body):
    root = app_container(docker)
    assert landlord.ask(PLACE_PATH, body) == (400, b"")
    assert not (root / "run/sds").exists()


@pytest.mark.parametrize("name", sorted(NEVER_PLACED))
def test_a_name_the_instance_places_for_itself_is_refused(landlord, docker, name):
    root = app_container(docker)
    status, body = landlord.ask(PLACE_PATH, ask(name=name))
    assert place_answer_from(status, body, "a-web-app", name).answer is Place.REFUSED
    assert not (root / "run/sds").exists()
