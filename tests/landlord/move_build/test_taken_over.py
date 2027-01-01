"""An app that was taken over, then moved to the landlord's build: its databases stay held on its
client's network, its takeover reads as done as before, and its put-back waits for the way back."""

import json

import pytest

from sds.checks.result import Answer
from sds.landlord.move_app import show_the_move
from sds.landlord.move_checks import MoveRefused
from sds.landlord.put_back_app import put_back
from tests.landlord.move_build.conftest import DATABASES, OLD, OURS, SHARED, STORE


@pytest.fixture
def taken_over(moving):
    moving.was_taken_over()
    return moving


def _put_back(moving):
    return put_back(moving.steps, "client-a", OLD, not_onboarded=True)


def test_its_databases_stay_held_through_the_move_and_its_way_back(taken_over):
    store = taken_over.docker.hosted[STORE]
    held = []
    for act in (taken_over.move, taken_over.put_back):
        taken_over.then = [lambda: held.append(set(taken_over.docker.hosted[STORE].networks))] * 3
        result = act()
        assert result.answer is Answer.PASSED, result.reason
        taken_over.world.hold()
        assert taken_over.docker.hosted[STORE] == store
    assert held == [{OURS}] * 6
    assert taken_over.gaps == []
    assert not [each for each in taken_over.hand.did if DATABASES in each]


def test_its_databases_are_held_again_after_they_start_on_the_shared_network(taken_over):
    taken_over.moved()
    store = taken_over.docker.hosted[STORE]
    taken_over.old_store_runs_on(SHARED)
    taken_over.world.hold()
    assert OURS in taken_over.docker.hosted[STORE].networks
    assert store.networks == (OURS,)


def test_its_old_application_started_again_is_put_on_the_clients_network(taken_over):
    taken_over.moved()
    assert taken_over.put_back().answer is Answer.PASSED
    [old] = [e for e in taken_over.docker.hosted.values() if OLD in e.labels.values()]
    assert old.networks == (OURS,)


def test_its_put_back_and_its_takeovers_move_are_refused_until_the_way_back(taken_over):
    for _ in range(2):
        taken_over.coolify.failing.add(("POST", "stop"))
        taken_over.move()
        before = taken_over.everything()
        with pytest.raises(MoveRefused, match="take it back with move_build first"):
            _put_back(taken_over)
        assert taken_over.everything() == before
        taken_over.coolify.failing.clear()
        taken_over.move()
    assert taken_over.put_back().answer is Answer.PASSED
    _put_back(taken_over)
    record = json.loads((taken_over.state / "moves" / f"client-a.{OLD}.json").read_text())
    assert record["state"] == "put_back"


def test_its_takeovers_move_prints_just_as_before_for_an_onboarding(taken_over, capfd):
    def shown():
        capfd.readouterr()
        show_the_move(taken_over.steps, "client-a", OLD)
        [line] = [json.loads(each) for each in capfd.readouterr().out.splitlines()]
        return {key: value for key, value in line.items() if key not in ("time", "printed_at")}

    before = shown()
    assert before["state"] == "moved"
    taken_over.moved()
    assert shown() == before
    assert taken_over.created()["uuid"] == taken_over.new
