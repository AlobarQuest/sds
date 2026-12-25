"""Rule 21, for the hold of a move's networks: what was missed is found, what failed is tried again,
and neither is silent."""

import fcntl
import threading

import pytest

from sds.checks.result import Answer
from sds.landlord.readiness import health_of, readiness_of
from tests.landlord.conftest import check_all_but_the_firewall, log_lines
from tests.landlord.moves.conftest import (
    DATABASE,
    NEW,
    NEW_NAME,
    OURS,
    SHARED,
    STORE,
    app_container,
    database_container,
    move_record,
)

NOT_HELD = "a move's networks aren't held"


def not_held(capfd):
    return [each["reason"] for each in log_lines(capfd.readouterr()) if each["event"] == NOT_HELD]


def test_rule_21_one_missed_while_the_landlord_was_down_is_swapped_on_the_first_look(world):
    world.place(move_record("moved"))
    world.runs(app_container(), database_container())
    assert world.hold().answer is Answer.PASSED
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, {OURS})


def test_rule_21_a_look_and_a_start_again_change_nothing_more(world):
    world.place(move_record("moved"))
    world.runs(app_container(), database_container())
    world.hold()
    done = list(world.docker.moved)
    world.starts += [lambda: NEW, lambda: STORE]
    world.hold()
    assert world.docker.moved == done


def test_rule_21_a_swap_that_stopped_between_its_two_steps_is_finished(world):
    world.place(move_record("moved"))
    world.runs(app_container(networks=()), database_container(networks=(SHARED, OURS)))
    world.hold()
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, {OURS})


def test_rule_21_a_failed_join_is_tried_again_at_once(world):
    world.place(move_record("moved"))
    world.runs(app_container())
    world.docker.failing_connects = 1
    assert world.hold().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}


def test_rule_21_a_join_that_still_fails_is_heard_and_done_at_the_next_look(world, capfd):
    world.place(move_record("moved"))
    world.runs(app_container())
    world.docker.failing_connects = 2
    found = world.hold()
    assert found.answer is Answer.FAILED and NEW_NAME in found.reason
    assert world.on(NEW) == set()
    [logged] = not_held(capfd)
    assert NEW_NAME in logged
    assert world.hold().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}


def test_rule_21_one_that_fails_on_its_start_is_looked_at_again_at_once(world):
    world.place(move_record("moved"))
    read_on = []

    def fails():
        world.docker.failing_connects = 2
        return world.start(app_container())()

    world.starts += [fails, lambda: read_on.append("read on")]
    assert world.hold().answer is Answer.FAILED
    assert read_on == []
    world.starts.clear()
    assert world.hold().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}


@pytest.mark.parametrize("container", [app_container(), database_container()])
def test_rule_21_with_no_network_to_join_nothing_is_taken_off_its_own(world, container):
    world.place(move_record("moved"))
    world.runs(container)
    del world.docker.networks_[OURS]
    assert world.hold().answer is Answer.FAILED
    assert world.docker.moved == []
    assert world.on(container.id) == {SHARED}


def test_rule_21_one_resource_that_fails_doesnt_stop_the_others(world):
    world.place(move_record("moved"))
    world.runs(database_container("not an id"), app_container())
    found = world.hold()
    assert found.answer is Answer.FAILED and DATABASE in found.reason
    assert world.on(NEW) == {OURS}


def test_rule_21_a_failure_that_stays_is_logged_once_and_the_starts_are_still_held(world, capfd):
    world.place(move_record("moved"))
    world.docker.failing.add("disconnect")
    world.runs(app_container())
    for _ in range(3):
        assert world.hold().answer is Answer.FAILED
    assert len(not_held(capfd)) == 1
    world.starts.append(world.start(database_container(networks=())))
    world.hold()
    assert world.on(STORE) == {OURS}


def test_rule_21_a_wake_that_keeps_failing_is_logged_once_and_the_starts_are_still_held(
    world, capfd
):
    world.place(move_record("moved"))
    world.docker.failing.add("start")
    for _ in range(3):
        assert world.hold().answer is Answer.FAILED
    assert len(not_held(capfd)) == 1
    world.starts.append(world.start(database_container()))
    world.hold()
    assert world.on(STORE) == {OURS}


def test_rule_21_with_no_events_everything_is_still_looked_at_and_the_failure_is_heard(
    world, capfd
):
    world.place(move_record("moved"))
    world.runs(app_container(), database_container())
    world.events_fail = True
    for _ in range(2):
        found = world.hold()
    assert found.answer is Answer.FAILED and "/events" in found.reason
    assert (world.on(NEW), world.on(STORE)) == ({OURS}, {OURS})
    assert len(not_held(capfd)) == 1


def test_rule_21_docker_failing_is_heard_and_the_next_look_is_whole(world, capfd):
    world.place(move_record("moved"))
    world.runs(app_container())
    world.docker.failing.add("containers")
    assert world.hold().answer is Answer.FAILED
    assert not_held(capfd)
    world.docker.failing.clear()
    assert world.hold().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}


def test_rule_21_a_failed_hold_fails_the_heartbeat_and_not_readiness_or_an_ask(world):
    check_all_but_the_firewall(world.running.served)
    served = world.served
    world.place(move_record("moved"))
    world.runs(app_container())
    world.docker.failing.add("disconnect")
    world.hold()
    assert NEW_NAME not in readiness_of(served).whole.reason
    found = health_of(served)
    assert found.answer is Answer.FAILED and NEW_NAME in found.reason
    assert world.running.ask("/v1/github-token", {"resource": "a-web"})[0] == 200


def test_rule_21_what_another_process_does_for_a_move_is_waited_for(world):
    world.place(move_record("moved"))
    world.runs(app_container())
    with (world.state / "moves.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        holding = threading.Thread(target=world.hold)
        holding.start()
        holding.join(0.3)
        assert holding.is_alive()
        assert world.docker.moved == []
    holding.join(10)
    assert world.on(NEW) == {OURS}
