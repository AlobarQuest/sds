"""Each command that takes one client serves that client, and that one alone, with another on the
server."""

import json

from kit import results_of
from onboarding_status import SHOW, main

from sds.checks.result import Answer
from sds.landlord.vendors import VendorFailed
from tests.landlord.server_kit.conftest import Box

FIRST, SECOND = "testclient-instance", "secondclient-instance"
STOP = "/run/sds/wardens-stop"


def wrong(world):
    return [each.check for each in results_of(world.fresh()) if each.answer is not Answer.PASSED]


def test_the_check_passes_for_each_client_and_says_whose_part_is_wrong(clients):
    clients.first.passes("--all")
    assert [wrong(world) for world in clients] == [[], []]
    clients.server.boxes[SECOND].networks.discard("sds-secondclient-landlord")
    assert [wrong(world) for world in clients] == [[], ["networks' members"]]


def test_one_clients_wardens_stop_leaves_the_others_as_it_is(clients):
    for world in clients:
        assert world.person_says("clear") == 0
    assert clients.first.person_says("stop") == 0

    def switches():
        return {name: clients.server.boxes[name].files[STOP][0] for name in (FIRST, SECOND)}

    assert switches() == {FIRST: b"stop\n", SECOND: b"clear\n"}
    for world in clients:
        assert world.run()[0] == 0
    assert switches() == {FIRST: b"stop\n", SECOND: b"clear\n"}


def test_each_clients_own_instance_asks_for_its_change_manager(clients):
    for world in clients:
        name = world.kit.settings.name
        [made] = world.held(f"{name}-change-manager")
        [box] = [b for n, b in clients.server.boxes.items() if n.startswith(f"{made}-")]
        assert box.networks == {f"sds-{name}-instance"}


def test_each_clients_bucket_is_its_own_in_the_one_buckets_file(clients):
    held = clients.landlord.files["/var/lib/sds-landlord/buckets.toml"][0].decode()
    assert '[clients.testclient]\nbucket = "made-up-client"' in held
    assert '[clients.secondclient]\nbucket = "second-bucket"' in held
    assert held.count("[landlord]") == 1


def test_a_clients_onboarding_goes_by_that_clients_part_of_the_server(clients, monkeypatch, capsys):
    """The instances aren't asked here, so a part that nothing is wrong with is couldn't check."""
    asked = clients.server.execute

    def execute(name, command, *rest):
        if command[0] == SHOW:
            raise VendorFailed("Docker answered 500 to POST /containers/exec")
        return asked(name, command, *rest)

    monkeypatch.setattr(clients.server, "execute", execute)
    clients.server.boxes["made-up"] = Box("made-up", 1, 1, {"sds-secondclient-landlord"})
    stands = []
    for world in clients:
        arguments = [str(world.kit.settings.file), "--member", "made-up-member"]
        lock = world.kit.root / "sds-kit.lock"
        kit = world.fresh()
        main(arguments, lambda _, kit=kit: kit, lambda: 0, lock, 0, lambda _: None)
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        stands += [line["answer"] for line in lines if line.get("step") == "the instance"]
    assert stands == ["couldn't check", "not done"]
