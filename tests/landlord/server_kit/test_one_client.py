"""The landlord is given its secrets only once its list holds a client, by a run that gets that far.
What a second client changes is in `two_clients/`."""

import pytest
from kit_server import Ran

from tests.landlord.server_kit.conftest import CLIENTS_FILE

PLACED = {"/run/sds/github-app-key", "/run/sds/coolify-token"}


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
def test_a_run_stopped_before_the_list_gives_the_landlord_no_secret(world, monkeypatch, stops, at):
    with monkeypatch.context() as broken:
        stops(world, broken)
        code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (3, at)
    held = landlords(world).files
    assert CLIENTS_FILE not in held and not PLACED & held.keys()

    assert world.run()[0] == 0
    assert b'"testclient-record"' in landlords(world).files[CLIENTS_FILE][0]
    assert landlords(world).files.keys() >= PLACED
    assert world.run()[2] == []


def test_the_landlords_secrets_are_placed_after_its_list(world):
    _, _, changes = world.run()
    [landlord] = world.server.named("landlord-")
    listed = changes.index(f"change list {landlord}")
    assert all(listed < changes.index(f"write {landlord} {path}") for path in PLACED)
