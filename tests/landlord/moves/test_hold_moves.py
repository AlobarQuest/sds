"""Which networks each state of a move holds its app's and its database's containers on, and what
the landlord does with no record of one."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.landlord.hold_moves import STALE_AFTER_S
from sds.landlord.launches import PROBE_PREFIX
from sds.landlord.reaper import reap
from tests.landlord.moves.conftest import (
    APP,
    DATABASE,
    NEW,
    OLD,
    OLD_NAME,
    OURS,
    SHARED,
    STORE,
    app_container,
    database_container,
    move_record,
    resource,
)

BOTH = {SHARED, OURS}


@pytest.mark.parametrize(
    ("state", "old", "new", "database"),
    [
        ("prepared", {SHARED}, {SHARED}, {SHARED}),
        ("moving", {SHARED}, {OURS}, BOTH),
        ("moved", {OURS}, {OURS}, {OURS}),
        ("putting_back", {SHARED}, {SHARED}, BOTH),
        ("put_back", {SHARED}, {SHARED}, {SHARED}),
    ],
)
def test_each_state_holds_its_containers_where_it_says(world, state, old, new, database):
    world.runs(app_container(OLD, OLD_NAME), app_container(), database_container())
    world.place(move_record(state))
    assert world.hold().answer is Answer.PASSED
    assert (world.on(OLD), world.on(NEW), world.on(STORE)) == (old, new, database)


@pytest.mark.parametrize("state", ["moving", "moved", "putting_back"])
def test_nothing_is_ever_put_on_a_hosting_network(world, state):
    world.runs(app_container(networks=(OURS,)), database_container(networks=(OURS,)))
    world.place(move_record(state))
    assert world.hold().answer is Answer.PASSED
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, {OURS})
    assert world.docker.moved == []


@pytest.mark.parametrize(
    ("other", "database"),
    [("prepared", BOTH), ("moving", BOTH), ("put_back", BOTH), ("moved", {OURS})],
)
def test_a_database_two_moves_share_stays_on_both_until_both_apps_have_moved(
    world, other, database
):
    world.runs(database_container())
    world.place(move_record("moved"))
    shares = [resource("app", "otherappuuid"), resource("database", DATABASE)]
    world.place(move_record(other, app="otherappuuid", resources=shares))
    assert world.hold().answer is Answer.PASSED
    assert world.on(STORE) == database


@pytest.mark.parametrize(
    ("record", "name"),
    [
        ("not JSON", "client-a.otherappuuid"),
        (move_record("gone", app="otherappuuid"), None),
        # Each names no client: it has none, or one the landlord's list doesn't give.
        ("not JSON", "otherappuuid"),
        ("not JSON", "client-z.otherappuuid"),
    ],
)
def test_while_a_record_that_may_need_it_is_damaged_a_database_stays_on_both(world, record, name):
    world.runs(app_container(), database_container())
    world.place(move_record("moved"))
    damaged = world.place(record, name)
    assert world.hold().answer is Answer.FAILED
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, BOTH)
    damaged.unlink()
    assert world.hold().answer is Answer.PASSED
    assert world.on(STORE) == {OURS}


def test_another_clients_damaged_record_keeps_no_database_on_both(world):
    world.runs(database_container())
    world.place(move_record("moved"))
    world.place("not JSON", "client-b.otherappuuid")
    assert world.hold().answer is Answer.FAILED
    assert world.on(STORE) == {OURS}


@pytest.mark.parametrize("ending", ["-20261215T200000", "-110000000002", ""])
def test_each_name_the_hosting_gives_an_apps_container_is_held(world, ending):
    world.runs(app_container(name=APP + ending))
    world.place(move_record("moved"))
    assert world.hold().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}


def test_a_new_container_with_an_old_ones_name_is_swapped(world):
    world.runs(app_container(name=OLD_NAME))
    world.place(move_record("moving"))
    world.hold()
    assert world.on(NEW) == {OURS}


def test_a_swap_leaves_first_and_joins_at_once_and_other_networks_are_left(world):
    world.runs(app_container(networks=(SHARED, "by-hand")))
    world.place(move_record("moved"))
    world.hold()
    name = world.docker.hosted[NEW].name
    assert world.docker.moved == [("disconnect", name, SHARED), ("connect", name, OURS)]
    assert world.on(NEW) == {OURS, "by-hand"}


@pytest.mark.parametrize("started", [app_container(), database_container()])
def test_a_container_that_starts_is_held_on_its_start(world, started):
    world.place(move_record("moved"))
    world.starts.append(world.start(started))
    assert world.hold().answer is Answer.PASSED
    assert world.streams == 1
    assert world.on(started.id) == {OURS}


def test_one_that_isnt_running_or_has_gone_is_left(world):
    world.runs(replace(app_container(), running=False))
    world.starts.append(lambda: "ff" * 32)
    world.place(move_record("moved"))
    assert world.hold().answer is Answer.PASSED
    assert world.docker.moved == []


def test_the_proxy_reads_docker_again_after_an_apps_swap_and_once_after_a_start(world):
    world.runs(app_container(networks=(OURS,)), database_container())
    world.place(move_record("moved"))
    world.hold()
    world.hold()
    assert len(world.wakes) == 1
    world.starts.append(world.start(app_container("0d" * 32)))
    world.hold()
    assert len(world.wakes) == 2
    world.holder, world.starts = world.restarted(), []
    world.hold()
    assert len(world.wakes) == 3


def test_a_databases_join_in_a_state_that_leaves_the_app_doesnt_wake_the_proxy(world):
    world.runs(app_container(), database_container())
    world.place(move_record("putting_back"))
    world.hold()
    assert world.on(STORE) == BOTH
    assert world.wakes == []


def test_the_reaper_removes_what_woke_the_proxy(world):
    world.place(move_record("moved"))
    world.hold()
    [woke] = world.wakes
    assert woke.startswith(PROBE_PREFIX) and world.docker.containers_[woke].started
    world.now.move(61)
    assert reap(world.running.launches) == [woke]


def test_a_wake_that_fails_is_said_and_done_at_the_next_look(world):
    world.runs(app_container())
    world.place(move_record("moved"))
    world.docker.failing.add("create_container")
    assert "the proxy can't be made to read Docker again" in world.hold().reason
    world.docker.failing.clear()
    assert world.hold().answer is Answer.PASSED
    assert len(world.wakes) == 1


class Untouched:
    """A Docker that no call may reach."""

    def __getattr__(self, name):
        raise AssertionError(f"Docker was asked for {name}")


@pytest.mark.parametrize("state", [None, "prepared", "put_back"])
def test_with_nothing_to_hold_docker_is_asked_nothing(world, state):
    if state is not None:
        world.place(move_record(state))
    world.running.launches.docker = Untouched()
    assert world.hold().answer is Answer.PASSED
    assert world.streams == 0


def test_a_landlord_with_no_record_writes_nothing_for_it(world):
    world.hold()
    assert not (world.state / "moves").exists()
    assert not (world.state / "moves.lock").exists()


def test_before_its_first_look_and_long_after_its_last_it_hasnt_passed(world):
    assert world.holder.look().answer is Answer.COULDNT_CHECK
    assert world.hold().answer is Answer.PASSED
    world.now.move(STALE_AFTER_S + 1)
    assert world.holder.look().answer is Answer.FAILED
