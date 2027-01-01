"""A move to the landlord's build, and its way back, when the hosting doesn't have one of the two
applications any more, or has neither: while one is left, one of the two commands ends with it
serving the app and its asks going through. What the hosting doesn't say is gone isn't."""

from functools import partial
from itertools import count

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, json_reply
from tests.landlord.move_build.conftest import (
    NAME,
    OLD,
    SITES,
    VALUE_MARK,
    Killed,
    moving_landlord,
    variable,
)

NEW = "newapp1"
DEPLOY, STOP = ("POST", "deploy"), ("POST", "stop")
COMMANDS = ["move", "put-back", "put-back --not-answering"]
WAYS_BACK = COMMANDS[1:]


def _act(moving, command):
    if command == "move":
        return moving.move()
    return moving.put_back(not_answering=command != "put-back")


def _stopped_at(moving, act, fails):
    moving.coolify.failing.add(fails)
    assert act().answer is Answer.COULDNT_CHECK
    moving.coolify.failing.clear()


def _moving_by_the_old(moving):
    moving.broken.add(NEW)
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.broken.clear()


def _moving_by_the_new(moving):
    _stopped_at(moving, moving.move, STOP)


def _moved(moving):
    moving.moved()


def _going_back_by_the_new(moving):
    _stopped_at(moving, moving.moved().put_back, DEPLOY)


def _going_back_by_the_old(moving):
    _stopped_at(moving, moving.moved().put_back, STOP)


def _back(moving):
    assert moving.moved().put_back().answer is Answer.PASSED


# How each state is reached, and which application the landlord's record names there.
REACHED = {
    "moving, the old one recorded": (_moving_by_the_old, "moving", OLD),
    "moving, the new one recorded": (_moving_by_the_new, "moving", NEW),
    "moved": (_moved, "moved", NEW),
    "going back, the new one recorded": (_going_back_by_the_new, "going_back", NEW),
    "going back, the old one recorded": (_going_back_by_the_old, "going_back", OLD),
    "back": (_back, "back", OLD),
}


def _expected(state, gone, command):
    """The answer, the state left, and the application that serves and that the asks reach."""
    if gone == [OLD, NEW]:
        return Answer.FAILED, state, None
    if gone == [OLD]:
        if command == "move":
            return Answer.PASSED, "moved", NEW
        return Answer.FAILED, state, NEW if state == "moved" else None
    if state == "back":
        # Nothing of the app's went: a move makes another new application.
        return Answer.PASSED, *(("moved", "newapp2") if command == "move" else ("back", OLD))
    if command == "move":
        return Answer.FAILED, state, None
    return Answer.PASSED, "back", OLD


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("gone", [[OLD], [NEW], [OLD, NEW]], ids=["old", "new", "both"])
@pytest.mark.parametrize("reached", REACHED)
def test_what_each_command_does_when_one_or_both_are_gone(moving, reached, gone, command, capfd):
    reach, state, recorded = REACHED[reached]
    others = moving.others()
    reach(moving)
    assert (moving.record()["state"], moving.created()["uuid"]) == (state, recorded)
    moving.coolify.deleted(*gone)
    moving.hand.did.clear()
    before = moving.everything()
    answer, left, serves = _expected(state, gone, command)
    result = _act(moving, command)
    assert (result.answer, moving.record()["state"]) == (answer, left), result
    if answer is Answer.FAILED:
        assert result.reason.startswith("refused, and nothing is changed")
        assert (moving.everything(), moving.hand.did) == (before, [])
    done = moving.everything()
    moving.hand.did.clear()
    again = _act(moving, command)
    assert again.answer is answer
    assert (moving.everything(), moving.hand.did) == (done, [])
    if serves is not None:
        for site in SITES:
            assert moving.serving(site) == [serves]
        assert moving.created()["uuid"] == serves
        assert moving.deploys() == 202
        assert moving.coolify.started[-1] == (serves, OTHER_COMMIT)
    else:
        assert moving.deploys() == 503
    assert moving.others() == others
    said = capfd.readouterr()
    assert VALUE_MARK not in "\n".join([said.out, said.err, repr(result), repr(again)])
    assert all(VALUE_MARK.encode() not in kept for kept in moving.kept().values())


@pytest.mark.parametrize("state", ["moved", "going back, the new one recorded"])
@pytest.mark.parametrize("command", WAYS_BACK)
def test_a_way_back_without_the_new_one_says_what_to_look_at_by_hand(moving, capfd, state, command):
    REACHED[state][0](moving)
    moving.coolify.variables[NEW].append(variable("LATER", VALUE_MARK))
    moving.coolify.deleted(NEW)
    capfd.readouterr()
    result = _act(moving, command)
    for said in (str(result.examined), capfd.readouterr().out):
        assert NEW in said
        assert "by hand" in said
        for each in ("variables", "domains", "commit"):
            assert each in said
        assert VALUE_MARK not in said


def test_a_move_without_the_old_one_says_what_to_look_at_by_hand(moving, capfd):
    _moving_by_the_old(moving)
    moving.coolify.deleted(OLD)
    capfd.readouterr()
    result = moving.move()
    for said in (str(result.examined), capfd.readouterr().out):
        assert OLD in said
        assert "by hand" in said


@pytest.mark.parametrize("state", ["moving, the new one recorded", "moved"])
def test_a_move_without_the_new_one_says_to_run_put_back(moving, state):
    REACHED[state][0](moving)
    moving.coolify.deleted(NEW)
    reason = moving.move().reason
    assert NEW in reason
    assert "run put-back" in reason


def test_a_way_back_without_the_new_one_runs_what_still_runs_of_it(moving):
    """Its containers can outlive it for a while, and say the commit that a later deploy gave."""
    moving.moved()
    assert moving.deploys() == 202
    moving.waits(1)
    moving.waits(1)
    del moving.coolify.apps[NEW]
    moving.coolify.stopping.add(NEW)
    assert moving.put_back().answer is Answer.PASSED
    assert moving.runs_of(OLD) == [OTHER_COMMIT]


def test_a_container_that_outlives_its_application_holds_the_way_back_until_its_removed(moving):
    moving.moved()
    del moving.coolify.apps[NEW]
    result = moving.put_back()
    assert result.answer is Answer.COULDNT_CHECK
    assert "remove its container" in result.reason
    moving.coolify.stopping.add(NEW)
    moving.waits(1)
    assert moving.put_back().answer is Answer.PASSED
    assert moving.serving() == [OLD]


def test_a_way_back_without_the_new_one_isnt_done_while_the_old_one_doesnt_answer(moving):
    moving.moved()
    moving.coolify.deleted(NEW)
    moving.broken.add(OLD)
    for command in WAYS_BACK:
        assert _act(moving, command).answer is Answer.COULDNT_CHECK
        assert moving.record()["state"] == "going_back"
    moving.broken.clear()
    assert moving.put_back().answer is Answer.PASSED


def test_a_domain_added_to_the_new_one_since_is_kept_when_the_old_one_is_gone(moving):
    added = "more.web-a.example.test"
    _going_back_by_the_new(moving)
    moving.coolify.apps[NEW]["fqdn"] += f",https://{added}"
    moving.coolify.deleted(OLD)
    assert moving.move().answer is Answer.PASSED
    assert moving.serving(added) == [NEW]


def test_a_move_without_the_old_one_builds_the_image_again_when_its_gone(moving):
    _back(moving)
    moving.coolify.deleted(OLD)
    image = moving.coolify.apps[NEW]["docker_registry_image_name"]
    moving.docker.remove_image(f"{image}:{COMMIT}", used=False)
    assert moving.move().answer is Answer.PASSED
    assert moving.built == [COMMIT, COMMIT]
    assert moving.serving() == [NEW]


@pytest.mark.parametrize(
    "state", ["moved", "going back, the new one recorded", "going back, the old one recorded"]
)
def test_the_wardens_stop_holds_the_recovery(moving, state):
    command, gone = ("move", OLD) if state.startswith("going") else ("put-back", NEW)
    REACHED[state][0](moving)
    moving.coolify.deleted(gone)
    moving.says("stop\n")
    moving.hand.did.clear()
    before = moving.everything()
    result = _act(moving, command)
    assert result.answer is Answer.FAILED
    assert "the Warden's stop" in result.reason
    assert (moving.everything(), moving.hand.did) == (before, [])
    moving.says("clear\n")
    assert _act(moving, command).answer is Answer.PASSED


@pytest.mark.parametrize(
    "instead",
    [
        TimeoutError("made up"),
        json_reply(500, {"message": VALUE_MARK}),
        json_reply(503, {"message": "Application not found."}),
        json_reply(401, {"message": "Unauthenticated."}),
        json_reply(403, {"message": "made up"}),
        # The proxy's own, when Coolify doesn't run; and Coolify's for an address it doesn't have.
        Reply(404, b"404 page not found\n"),
        json_reply(404, {"message": "Not found."}),
        Reply(200, b"<html>made up</html>"),
        json_reply(200, {"uuid": "another"}),
    ],
    ids=["timeout", "500", "503", "401", "403", "proxy", "address", "page", "another"],
)
@pytest.mark.parametrize("unread", [OLD, NEW])
@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("state", ["moving, the old one recorded", "moved", "back"])
def test_one_that_cant_be_read_is_couldnt_check_and_changes_nothing(
    moving, state, command, unread, instead
):
    REACHED[state][0](moving)
    moving.coolify.reads_as[unread] = instead
    moving.hand.did.clear()
    before = moving.everything()
    assert _act(moving, command).answer is Answer.COULDNT_CHECK
    assert (moving.everything(), moving.hand.did) == (before, [])


def _each_stop(tmp_path, monkeypatch, prepare, act):
    """A server for each change that `act` makes, with the command killed just after it."""
    for after in count(1):
        assert after < 30
        with moving_landlord(tmp_path / f"killed-after-{after}", monkeypatch) as moving:
            prepare(moving)
            moving.hand.killed_after = after
            try:
                act(moving)
            except Killed:
                yield moving
                continue
            return


@pytest.mark.parametrize("way", ["there", "back"])
@pytest.mark.parametrize("gone", ["old", "new", "both"])
def test_whichever_step_it_stopped_after_one_command_ends_it_with_the_one_that_is_left(
    tmp_path, monkeypatch, way, gone
):
    prepare = (lambda moving: None) if way == "there" else _moved
    act = (lambda moving: moving.move()) if way == "there" else (lambda moving: moving.put_back())
    seen = 0
    for moving in _each_stop(tmp_path, monkeypatch, prepare, act):
        uuids = {"old": [OLD], "new": [moving.new], "both": [OLD, moving.new]}[gone]
        if gone != "old" and moving.new is None:
            continue
        seen += 1
        # What the last step made, such as the new application, may not be in the record yet.
        moving.coolify.deleted(*uuids)
        left = moving.new if gone == "old" else OLD if gone == "new" else None
        before = moving.everything()
        results = [moving.move(), moving.put_back()]
        why = moving.hand.did, results
        if left is None:
            assert [each.answer for each in results] == [Answer.FAILED] * 2, why
            assert moving.everything() == before
            continue
        assert Answer.PASSED in [each.answer for each in results], why
        assert moving.record()["state"] == ("moved" if gone == "old" else "back")
        assert moving.serving() == [left]
        assert moving.created()["uuid"] == left
        assert moving.deploys() == 202
    assert seen >= 6


@pytest.mark.parametrize(
    ("reached", "command", "gone", "left"),
    [
        ("moved", "put-back", NEW, OLD),
        ("going back, the new one recorded", "move", OLD, NEW),
        ("going back, the old one recorded", "move", OLD, NEW),
        ("back", "move", OLD, NEW),
    ],
)
def test_a_recovery_killed_after_any_change_is_finished_by_running_it_again(
    tmp_path, monkeypatch, reached, command, gone, left
):
    def prepare(moving):
        REACHED[reached][0](moving)
        moving.coolify.deleted(gone)
        moving.hand.did.clear()

    for moving in _each_stop(tmp_path, monkeypatch, prepare, partial(_act, command=command)):
        result = _act(moving, command)
        assert result.answer is Answer.PASSED, (moving.hand.did, result.reason)
        assert moving.serving() == [left]
        assert moving.created(name=NAME)["uuid"] == left
        assert moving.deploys() == 202
