"""Rule 30: a move's record is checked whole at each read. A damaged one has nothing held for it,
and is said, and the other clients' go on."""

import json

import pytest

from sds.checks.result import Answer
from tests.landlord.moves.conftest import (
    APP,
    DATABASE,
    NEW,
    OLD,
    OURS,
    app_container,
    database_container,
    move_record,
    resource,
)

SHAPES = [
    ("client", "Client A"),
    ("app", "Not A Uuid"),
    ("state", "made-up"),
    ("state", None),
    ("list_fingerprint", "1D" * 32),
    ("proposal_fingerprint", "2e" * 31),
    ("commit", "main"),
    ("started_at", "2026-12-15T20:00:00"),
    ("changed_at", 1),
    ("apps_network", ""),
    ("resources", {}),
    ("resources", ["made-up"]),
    ("resources", []),
    ("resources", [resource("database", DATABASE)]),
    ("resources", [resource("app", "otherappuuid")]),
    ("resources", [resource("app", APP), resource("app", "otherappuuid", name="another")]),
    ("resources", [resource("app", APP), resource("database", APP)]),
    ("resources", [resource("app", APP), resource("database", DATABASE, name="shop-app")]),
    ("old_containers", OLD),
    ("old_containers", ["made-up-name"]),
    ("old_containers", [OLD, OLD]),
    ("before", None),
    ("before", []),
]
RESOURCES = [
    {"kind": "cache"},
    {"name": "Not A Name"},
    {"uuid": 7},
    {"leaves": "--net"},
    {"cpu_millicores": 0},
    {"cpu_millicores": True},
    {"memory_mib": "256"},
    {"more": 1},
]
NOT_ONE_OBJECT = [
    "",
    "[]",
    "{",
    json.dumps(move_record("moved", more=1)),
    json.dumps(move_record("moved")).replace('"state"', '"state": "put_back", "state"'),
]


def nothing_held(world, record, name=f"client-a.{APP}"):
    world.runs(app_container(), database_container())
    path = world.place(record, name)
    world.hold()
    found = world.hold()
    assert (world.docker.moved, world.wakes, world.streams) == ([], [], 0)
    assert found.answer is Answer.FAILED
    assert path.stem in found.reason


@pytest.mark.parametrize("lacking", list(move_record()))
def test_rule_30_a_record_without_one_of_its_keys_is_damaged(world, lacking):
    given = move_record("moved")
    del given[lacking]
    nothing_held(world, given)


@pytest.mark.parametrize(("key", "value"), SHAPES)
def test_rule_30_a_value_not_of_its_shape_is_damaged(world, key, value):
    nothing_held(world, {**move_record("moved"), key: value}, f"client-a.{APP}")


@pytest.mark.parametrize("changed", RESOURCES, ids=str)
def test_rule_30_a_resource_not_of_its_shape_is_damaged(world, changed):
    given = [resource("app", APP), resource("database", DATABASE) | changed]
    nothing_held(world, move_record("moved", resources=given))


@pytest.mark.parametrize("text", NOT_ONE_OBJECT)
def test_rule_30_what_isnt_one_object_with_its_keys_is_damaged(world, text):
    nothing_held(world, text)


@pytest.mark.parametrize("name", [APP, f"client-b.{APP}", "client-a.otherappuuid", f"x.y.{APP}"])
def test_rule_30_a_file_named_for_another_client_or_app_is_damaged(world, name):
    nothing_held(world, move_record("moved"), name)


def test_rule_30_one_damaged_record_doesnt_stop_anothers_move(world):
    world.runs(app_container())
    world.place(move_record("moved"))
    world.place("{", "client-b.otherappuuid")
    found = world.hold()
    assert found.answer is Answer.FAILED
    assert "client-b.otherappuuid" in found.reason
    assert world.on(NEW) == {OURS}


def test_rule_30_with_no_list_to_check_a_record_by_nothing_is_held(world):
    world.runs(app_container())
    world.running.paths["clients"].write_text("not a list")
    world.place(move_record("moved"))
    assert world.hold().answer is Answer.FAILED
    assert (world.docker.moved, world.streams) == ([], 0)
