"""Rule 18: a move's record is acted on only for its own client's network, and for what no other
client holds."""

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import record_table
from tests.landlord.creates.conftest import HOSTED_LIST
from tests.landlord.moves.conftest import (
    APP,
    DATABASE,
    NEW,
    OURS,
    SHARED,
    app_container,
    database_container,
    move_record,
    resource,
)


@pytest.fixture
def standing(world):
    world.runs(app_container(), database_container())
    return world


def nothing_held(world, reason):
    world.hold()
    found = world.hold()
    assert found.answer is Answer.FAILED
    assert reason in found.reason
    assert (world.docker.moved, world.wakes, world.streams) == ([], [], 0)


@pytest.mark.parametrize("network", ["client-b-apps", "client-a-instance", SHARED])
def test_rule_18_only_the_clients_own_apps_network_is_joined(standing, network):
    standing.place(move_record("moved", apps_network=network))
    nothing_held(standing, "apps_network")


@pytest.mark.parametrize("network", ["client-b-apps", "client-b-instance", OURS])
def test_rule_18_nothing_is_taken_off_a_clients_network(standing, network):
    resources = [resource("app", APP, leaves=network), resource("database", DATABASE)]
    standing.place(move_record("moved", resources=resources))
    nothing_held(standing, "leaves")


@pytest.mark.parametrize("uuid", [APP, DATABASE])
def test_rule_18_what_another_client_is_listed_with_is_left(standing, uuid):
    listed = HOSTED_LIST.replace("appuuidb1", uuid)
    standing.running.paths["clients"].write_text(listed)
    standing.place(move_record("moved"))
    nothing_held(standing, "another client holds")


def test_rule_18_what_the_landlord_created_for_another_client_is_left(standing):
    limits = {"cpu_millicores": 1, "memory_mib": 1}
    record = {"client": "client-b", "kind": "database", "uuid": DATABASE, **limits}
    standing.running.launches.journal.write_created("b-store", record)
    standing.place(move_record("moved"))
    nothing_held(standing, "another client holds")


def test_rule_18_what_two_clients_moves_name_is_left_for_both(standing):
    standing.place(move_record("moved"))
    others = [resource("app", "otherappuuid"), resource("database", DATABASE)]
    given = {"client": "client-b", "app": "otherappuuid", "apps_network": "client-b-apps"}
    standing.place(move_record("moved", resources=others, **given))
    nothing_held(standing, f"client-a.{APP}: another client's move")
    assert "client-b.otherappuuid: another client's move" in standing.holder.look().reason


def test_rule_18_a_clients_own_record_is_never_moved(standing):
    record = record_table(uuid=DATABASE)
    standing.running.paths["clients"].write_text(HOSTED_LIST + record)
    standing.place(move_record("moved"))
    nothing_held(standing, "a client's own record")


def test_rule_18_a_client_the_list_doesnt_name_has_nothing_held(standing):
    standing.place(move_record("moved", client="client-c"))
    nothing_held(standing, "the landlord's list doesn't name its client")


def test_rule_18_what_the_client_itself_holds_already_is_held(standing):
    standing.running.paths["clients"].write_text(HOSTED_LIST.replace("appuuida1", APP))
    standing.place(move_record("moved"))
    assert standing.hold().answer is Answer.PASSED
    assert standing.on(NEW) == {OURS}
