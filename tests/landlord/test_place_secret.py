"""Placing one secret (D-168): the value as a read-only file at `/run/sds/<name>` in the one running
container of an app on the asking client's list, readable only by its user, and never echoed."""

import stat

import pytest

from sds.identity_and_secrets.landlord_place import (
    PLACE_PATH,
    RESERVED_NAMES,
    Place,
    place_answer_from,
)
from sds.landlord.vendors import NewContainer
from tests.landlord.conftest import PINNED_IMAGE, made_up_token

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


@pytest.mark.parametrize("name", sorted(RESERVED_NAMES))
def test_a_name_the_instance_places_for_itself_is_refused(landlord, docker, name):
    root = app_container(docker)
    status, body = landlord.ask(PLACE_PATH, ask(name=name))
    assert place_answer_from(status, body, "a-web-app", name).answer is Place.REFUSED
    assert not (root / "run/sds").exists()
