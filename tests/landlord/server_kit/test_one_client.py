"""A landlord serves one client from the moment it's on that client's network: a run for another
client is refused before it changes anything, wherever the first client's run stopped, and the
landlord is given its two secrets only once its list says whose it is."""

from dataclasses import replace

import pytest
from kit_derived import read_settings
from kit_server import Ran

from sds.identity_and_secrets.values import SecretValue
from tests.landlord.server_kit.conftest import CLIENTS_FILE, SECRETS, World

PLACED = {"/run/sds/github-app-key", "/run/sds/coolify-token"}


@pytest.fixture
def second(world, changed_settings):
    """The same server and Coolify, and a second client's settings and secrets."""
    settings = read_settings(changed_settings(("testclient", "secondclient")))
    secrets = SECRETS | {"github_app_key": "TheSecondClientsOwnKey"}
    kit = replace(
        world.kit,
        settings=settings,
        read_secrets=lambda _: {name: SecretValue(value) for name, value in secrets.items()},
    )
    for name in ("sds-secondclient-apps", "sds-secondclient-instance"):
        world.coolify.destinations[name] = f"destination-{name}"
    return World(world.server, world.coolify, kit, world.capsys)


def landlords(world):
    [name] = world.server.named("landlord-")
    return world.server.boxes[name]


def no_health(world, broken):
    broken.setattr(world.server, "unhealthy", _Landlords())


class _Landlords:
    def __contains__(self, name):
        return name.startswith("landlord-")


def no_database(world, broken):
    make = world.coolify._make

    def made(kind, given):
        if kind == "postgresqls":
            raise OSError("made up")
        return make(kind, given)

    broken.setattr(world.coolify, "_make", made)


def no_list(world, broken):
    broken.setattr(world.server, "_change_list", lambda name, given: Ran(3, ""))


STOPS = [
    (no_health, "landlord's files"),
    (no_database, "record's database"),
    (no_list, "landlord's list"),
]


@pytest.mark.parametrize(("stops", "at"), STOPS)
def test_a_run_stopped_before_the_list_keeps_the_landlord_its_clients(
    world, second, monkeypatch, stops, at
):
    with monkeypatch.context() as broken:
        stops(world, broken)
        code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, at)
    held = landlords(world).files
    assert CLIENTS_FILE not in held and not PLACED & held.keys()

    before = dict(held)
    code, lines, changes = second.run()
    assert (code, lines[-1]["at"], changes) == (1, "landlord's one client", [])
    assert "another client" in lines[-2]["reason"]
    assert landlords(world).files == before

    assert world.run()[0] == 0
    assert b'"testclient-record"' in landlords(world).files[CLIENTS_FILE][0]
    assert landlords(world).files.keys() >= PLACED
    assert world.run()[2] == []


def test_the_landlords_secrets_are_placed_after_its_list(world):
    _, _, changes = world.run()
    [landlord] = world.server.named("landlord-")
    listed = changes.index(f"change list {landlord}")
    assert all(listed < changes.index(f"write {landlord} {path}") for path in PLACED)


def test_a_landlord_with_a_list_and_no_container_is_left_to_its_client(world, second):
    """Its list is on its volume, so the next run that starts it reads it there."""
    world.run()
    [landlord] = world.server.named("landlord-")
    held = dict(landlords(world).files)
    del world.server.boxes[landlord]
    code, lines, _ = second.run()
    assert (code, lines[-1]["at"]) == (1, "landlord's files")
    assert "another client" in lines[-2]["reason"]
    assert landlords(world).files == held
    assert not any("secondclient" in each for each in landlords(world).networks)
