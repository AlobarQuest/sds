"""What changed while a move rested, or between its checks and its writes: it's looked at again
before the move goes on, and a put-back never deploys over what someone else deployed."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import NoAnswer
from sds.landlord.created import created_record
from sds.landlord.setups import Limits
from tests.landlord.conftest import COMMIT, OTHER_COMMIT
from tests.landlord.move_app.conftest import (
    APPS_NAME,
    DATABASES_NAME,
    OLD,
    OURS,
    PIN,
    SHARED,
    STORE,
    Killed,
    app_container,
)
from tests.landlord.take_over.conftest import APP, APPS, DATABASES


def _rests(moving):
    """Leaves the move at `moving`, before its deployment, by the Warden's stop."""
    moving.then.append(lambda: moving.says("stop"))
    assert moving.move().answer is Answer.FAILED
    assert (moving.record()["state"], moving.coolify.deployed) == ("moving", [])
    moving.says("clear")


def _gives_more(moving):
    moving.coolify.replies[APPS]["limits_cpus"] = "0.75"
    moving.docker.standing[OLD] = {"limits": Limits(750, 256)}


CHANGES = {
    "its limits are others": (_gives_more, "has other limits than when the move began"),
    "a push deploys it": (
        lambda moving: moving.coolify.replies[APPS]["settings"].update(is_auto_deploy_enabled=True),
        "a push deploys the app",
    ),
    "its database is public": (
        lambda moving: moving.coolify.replies[DATABASES].update(is_public=True),
        "is public",
    ),
    "another user is connected": (
        lambda moving: moving.connected.append("192.0.2.9"),
        "another user connected",
    ),
    "the list is another": (
        lambda moving: moving.coolify.replies[APPS].update(name="Another name"),
        "what runs now isn't what the approved list says",
    ),
}


@pytest.mark.parametrize("change", CHANGES)
def test_a_move_that_rested_is_checked_again_before_it_deploys(moving, change):
    _rests(moving)
    changed, reason = CHANGES[change]
    changed(moving)
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert reason in result.reason
    assert "nothing is changed" not in result.reason
    assert (moving.record()["state"], moving.coolify.deployed) == ("moving", [])
    assert moving.put_back().answer is Answer.PASSED


def test_a_deployment_that_failed_is_checked_before_the_next_one(moving):
    moving.coolify.healthy = False
    assert moving.move().answer is Answer.FAILED
    # The next one is under way when the move is run again, and fails while it waits.
    moving.coolify._deploy()
    moving.connected.append("192.0.2.9")
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert (moving.record()["state"], moving.coolify.deployed) == ("moving", [COMMIT, COMMIT])
    assert "another user connected" in moving.move().reason
    assert moving.coolify.deployed == [COMMIT, COMMIT]


def test_a_move_isnt_done_while_something_else_uses_its_database(moving):
    moving.then += [lambda: None, lambda: moving.connected.append("192.0.2.9")]
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert "another user connected" in result.reason
    assert (moving.record()["state"], moving.databases) == ("moving", {SHARED, OURS})
    moving.connected.pop()
    assert moving.move().answer is Answer.PASSED


@pytest.mark.parametrize(
    "stands", [{"health": "unhealthy"}, None], ids=["it isn't healthy", "it's gone"]
)
def test_a_move_run_again_once_moved_looks_at_the_app(moving, stands):
    moving.moved()
    if stands is None:
        del moving.docker.hosted[moving.coolify.new]
    else:
        moving.docker.standing[moving.coolify.new] = stands
    assert moving.move().answer is Answer.COULDNT_CHECK


def test_a_move_that_was_only_prepared_is_put_back_with_no_deployment(moving):
    moving.hand.killed_after = 3
    with pytest.raises(Killed):
        moving.move()
    # Someone deploys another commit, and sets the pin, before the move goes on.
    moving.runs_as(OLD, image=f"{APP}:{OTHER_COMMIT}")
    moving.coolify.replies[APPS]["git_commit_sha"] = OTHER_COMMIT
    assert "put it back first" in moving.move().reason
    moving.hand.did.clear()
    assert moving.put_back().answer is Answer.PASSED
    assert moving.hand.did == [
        ("write", "put_back"),
        ("forget", APPS_NAME),
        ("forget", DATABASES_NAME),
    ]
    assert moving.coolify.replies[APPS]["git_commit_sha"] == OTHER_COMMIT
    assert moving.move().answer is Answer.PASSED
    assert moving.coolify.deployed == [OTHER_COMMIT]


def test_a_put_back_never_deploys_over_another_commit(moving):
    moving.moved()
    moving.runs_as(moving.coolify.new, image=f"{APP}:{OTHER_COMMIT}")
    result = moving.put_back()
    assert result.answer is Answer.FAILED
    assert "someone deployed another commit" in result.reason
    assert (moving.coolify.deployed, moving.databases) == ([COMMIT], {SHARED, OURS})
    # Once they deploy it again in the hosting, it stands on the shared network, and that's back.
    del moving.docker.hosted[moving.coolify.new]
    moving.docker.hosted[OLD] = app_container(commit=OTHER_COMMIT)
    assert moving.put_back().answer is Answer.PASSED
    assert (moving.coolify.deployed, moving.databases) == ([COMMIT], {SHARED})
    assert moving.coolify.replies[APPS]["git_commit_sha"] == PIN


@pytest.mark.parametrize("act", ["move", "put_back"])
def test_a_deployment_whose_reply_was_lost_is_waited_for_and_not_asked_twice(moving, act):
    if act == "put_back":
        moving.moved()
    before = len(moving.coolify.deployed)
    started = moving.coolify._deploy

    def lost():
        moving.coolify._deploy = started
        started()
        raise NoAnswer("made up")

    moving.coolify._deploy = lost
    assert getattr(moving, act)().answer is Answer.COULDNT_CHECK
    assert getattr(moving, act)().answer is Answer.PASSED
    assert len(moving.coolify.deployed) == before + 1


def test_a_name_taken_since_it_was_checked_is_never_written_over(moving):
    clients = moving.landlord.clients
    theirs = created_record("client-a", "app", "anotheruuid1", 1, 1)
    does = moving.hand.does

    def claimed(*act):
        does(*act)
        if act == ("write", "prepared"):
            clients.write_created(APPS_NAME, theirs)

    moving.hand.does = claimed
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert "another record holds its name" in result.reason
    assert moving.created()[f"client-a.{APPS_NAME}"] == theirs


def test_limits_that_changed_since_it_was_prepared_are_recorded(moving):
    moving.hand.killed_after = 3
    with pytest.raises(Killed):
        moving.move()
    _gives_more(moving)
    moving.docker.limits = Limits(500, 256)
    result = moving.move()
    assert result.answer is Answer.PASSED, result.reason
    assert moving.created()[f"client-a.{APPS_NAME}"]["cpu_millicores"] == 750


def test_a_damaged_record_of_its_name_is_never_passed_over(moving):
    moving.moved()
    path = moving.state / "created" / f"client-a.{DATABASES_NAME}.json"
    whole = path.read_text()
    path.write_text("not JSON")
    # The list can't be read whole for the client either.
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    path.write_text(whole)
    assert moving.put_back().answer is Answer.PASSED
    assert set(moving.docker.hosted[STORE].networks) == {SHARED}
