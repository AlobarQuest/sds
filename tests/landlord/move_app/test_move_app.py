"""A whole move of an app and its database, and a whole put-back, each act in its order."""

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import COMMIT, OTHER_COMMIT
from tests.landlord.move_app.conftest import (
    APPS_NAME,
    DATABASES_NAME,
    OLD,
    OURS,
    PIN,
    SHARED,
    STORE,
)
from tests.landlord.take_over.conftest import APP, APPS, DATABASE

THE_MOVE = [
    ("write", "prepared"),
    ("record", APPS_NAME),
    ("record", DATABASES_NAME),
    ("write", "moving"),
    ("pin", COMMIT),
    ("deploy", COMMIT),
    ("write", "moved"),
]
THE_PUT_BACK = [
    ("write", "putting_back"),
    ("connect", SHARED),
    ("pin", COMMIT),
    ("deploy", COMMIT),
    ("pin", PIN),
    ("write", "put_back"),
    ("disconnect", OURS),
    ("forget", APPS_NAME),
    ("forget", DATABASES_NAME),
]


def test_a_whole_move_does_each_thing_in_its_order(moving):
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason
    assert moving.hand.did == THE_MOVE
    assert (moving.apps, moving.databases) == ([(OURS,)], {OURS})
    assert moving.coolify.deployed == [COMMIT]
    # It was asked at its own address before the move, and again before and after `moved`.
    assert moving.site.asked.count("https://shop.example.test/health") == 3


def test_the_landlords_records_give_the_client_the_app_and_its_database(moving):
    moving.moved()
    client = moving.landlord.clients.read()["client-a"]
    assert client.apps[APPS_NAME] == APP
    assert client.databases == {DATABASES_NAME: DATABASE}
    limits = [(e["cpu_millicores"], e["memory_mib"]) for e in moving.created().values()]
    assert limits == [(500, 256), (500, 256)]


def test_what_a_put_back_needs_is_recorded_before_anything_changes(moving):
    moving.moved()
    record = moving.record()
    limits = {"cpu_millicores": 500, "memory_mib": 256}
    assert record["before"] == {
        "pin": PIN,
        "containers": {OLD: [SHARED], STORE: [SHARED]},
        "limits": {APP: limits, DATABASE: limits},
    }
    assert (record["commit"], record["old_containers"]) == (COMMIT, [OLD])


def test_a_whole_put_back_does_each_thing_in_its_order(moving):
    result = moving.moved().put_back()
    assert result.answer is Answer.PASSED, result.reason
    assert moving.hand.did == THE_PUT_BACK
    assert (moving.apps, moving.databases) == ([(SHARED,)], {SHARED})
    assert moving.coolify.replies[APPS]["git_commit_sha"] == PIN
    assert moving.created() == {}
    assert moving.coolify.deployed == [COMMIT, COMMIT]


def test_no_database_or_volume_is_created_or_deleted(moving):
    store = moving.docker.hosted[STORE]
    moving.moved().put_back()
    left = moving.docker.hosted[STORE]
    assert (left.id, left.running, left.networks) == (store.id, True, (SHARED,))
    # The one container made is the probe that has the proxy read Docker again.
    assert {name.split("-")[0] for name, _ in moving.docker.created} == {"probe"}
    assert moving.docker.removed == []
    changes = {each for each in moving.coolify.sent if each[0] != "GET"}
    assert changes == {("PATCH", APPS), ("POST", "/api/v1/deploy")}


def test_an_app_put_back_can_be_moved_again(moving):
    assert moving.moved().put_back().answer is Answer.PASSED
    moving.hand.did.clear()
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason
    assert moving.hand.did == THE_MOVE


def test_a_new_app_that_isnt_healthy_leaves_the_old_one_running_and_can_be_put_back(moving):
    moving.coolify.healthy = False
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "no new container" in result.reason
    assert (moving.record()["state"], moving.apps) == ("moving", [(SHARED,)])
    assert moving.databases == {SHARED, OURS}
    # The old one still stands well there, so nothing is deployed.
    assert moving.put_back().answer is Answer.PASSED
    assert moving.coolify.deployed == [COMMIT]
    assert (moving.apps, moving.databases, moving.created()) == ([(SHARED,)], {SHARED}, {})


def test_an_app_that_failed_after_it_moved_is_put_back(moving):
    moving.moved()
    moving.docker.standing[moving.coolify.new] = {"health": "unhealthy"}
    result = moving.put_back()
    assert result.answer is Answer.PASSED, result.reason
    assert moving.apps == [(SHARED,)]


def test_an_app_that_doesnt_answer_at_its_address_isnt_moved(moving):
    moving.then.append(lambda: setattr(moving.site, "status", 502))
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert "shop.example.test answered 502" in result.reason
    assert moving.record()["state"] == "moving"
    moving.site.status = 200
    assert moving.move().answer is Answer.PASSED
    assert moving.coolify.deployed == [COMMIT]


def test_a_new_container_at_another_commit_is_never_taken_as_moved(moving):
    def another():
        moving.coolify.deployed[-1:] = [OTHER_COMMIT]

    moving.then += [lambda: None, another]
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "the app runs another commit than the move's" in result.reason
    assert moving.record()["state"] == "moving"


def test_with_no_landlord_to_hold_the_networks_nothing_is_deployed(moving):
    moving.holds = False
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert f"isn't on just {SHARED} and {OURS}" in result.reason
    assert moving.coolify.deployed == []


def test_a_deployment_that_never_ends_is_couldnt_check(moving):
    moving.coolify.stuck = True
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert "after 1800 seconds, a deployment of the app is under way" in result.reason


def test_a_database_another_move_may_need_stays_on_the_clients_network(moving):
    moving.moved()
    (moving.state / "moves" / "client-a.otherappuuid.json").write_text("not JSON")
    result = moving.put_back()
    assert result.answer is Answer.COULDNT_CHECK
    assert (moving.record()["state"], moving.databases) == ("put_back", {SHARED, OURS})
    (moving.state / "moves" / "client-a.otherappuuid.json").unlink()
    assert moving.put_back().answer is Answer.PASSED
    assert (moving.databases, moving.created()) == ({SHARED}, {})


@pytest.mark.parametrize("given", [{"client": "client-b"}, {"app": "otherappuuid"}])
def test_an_app_with_no_move_recorded_isnt_put_back(moving, given):
    moving.moved()
    before = moving.everything()
    result = moving.put_back(**given)
    assert result.answer is Answer.FAILED
    assert "no move of the app is recorded" in result.reason
    assert (moving.everything(), moving.hand.did) == (before, [])


def test_a_put_back_under_way_is_finished_before_a_move(moving):
    moving.moved()
    moving.coolify.healthy = False
    assert moving.put_back().answer is not Answer.PASSED
    assert moving.record()["state"] == "putting_back"
    moving.hand.did.clear()
    assert "its put-back is under way" in moving.refused()


def test_a_move_under_way_for_another_approval_is_refused(moving):
    moving.moved()
    assert "another approval" in moving.refused(proposal_fingerprint="3f" * 32)


@pytest.mark.parametrize("resumed", [False, True])
def test_an_app_isnt_put_back_unless_the_caller_says_its_member_isnt_onboarded(moving, resumed):
    moving.moved()
    if resumed:
        moving.coolify.healthy = False
        assert moving.put_back().answer is not Answer.PASSED
        assert moving.record()["state"] == "putting_back"
        moving.hand.did.clear()
    before = moving.everything()
    result = moving.put_back(not_onboarded=False)
    assert result.answer is Answer.FAILED
    assert "--not-onboarded" in result.reason
    assert (moving.everything(), moving.hand.did) == (before, [])
