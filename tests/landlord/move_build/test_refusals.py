"""What a move to the landlord's build refuses, each before it changes anything, and every reason at
once."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.landlord.build_move_checks import NOT_THE_CLIENTS
from sds.landlord.created import CHANGE_MANAGER, created_record
from sds.landlord.setups import Limits
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import OTHER_COMMIT
from tests.landlord.move_build.conftest import (
    DATABASES_NAME,
    NAME,
    OLD,
    OTHERS,
    OTHERS_NAME,
    SHARED,
    VALUE_MARK,
    variable,
)
from tests.landlord.moves.conftest import move_record, place_move

STORAGE = {
    "persistent_storages": [{"name": "made-up-data", "mount_path": "/data"}],
    "file_storages": [],
}


def _is_set(**changed):
    return lambda moving: moving.coolify.apps[OLD].update(changed)


def _has_settings(**changed):
    return lambda moving: moving.coolify.apps[OLD]["settings"].update(changed)


def _has(key, value="x", **flags):
    return lambda moving: moving.coolify.variables[OLD].append(variable(key, value, **flags))


def _runs_as(**changed):
    return lambda moving: moving.old_runs_as(**changed)


def _stands(moving, **how):
    moving.docker.standing[moving.coolify.newest(OLD)] = how


def _dockerfile(text, **changed):
    def given(moving):
        moving.code.files["web/Dockerfile"] = ("100644", moving.code.files["web/Dockerfile"][1])
        moving.code.files["web/Dockerfile"] = (
            "100644",
            moving.code.files["web/Dockerfile"][1] + text,
        )
        for key, value in changed.items():
            _has(key, value, is_buildtime=True)(moving)

    return given


def _no_room(moving):
    listed = (moving.folder / "clients.toml").read_text()
    at = listed.index("[clients.client-a")
    start = listed.index("memory_mib = ", at)
    end = listed.index("\n", start)
    (moving.folder / "clients.toml").write_text(f"{listed[:start]}memory_mib = 1000{listed[end:]}")


def _has_a_stranger(moving):
    app = moving.coolify.apps[OTHERS] | {"uuid": "stranger1", "project": "projecta"}
    moving.coolify.apps["stranger1"] = app | {"name": f"{NAME} (built by the landlord)"}


def _keeps_an_ask_off_branch(moving):
    moving.code.off_branch.add(moving.runs_of(OLD)[0])


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        (
            lambda m: m.coolify.storages.update({OLD: STORAGE}),
            "the app has storage of its own, which a new application wouldn't have: /data",
        ),
        (_is_set(limits_cpus="0", limits_memory="0"), "has no CPU limit or no memory limit"),
        (lambda m: _stands(m, health="unhealthy"), "the app isn't healthy now"),
        (lambda m: _stands(m, limits=Limits(250, 256)), "other limits than the hosting gives"),
        (_is_set(health_check_enabled=False), "the app's health check is off"),
        (lambda m: m.coolify.statuses.update({OLD: ["queued"]}), "deployment"),
        (_runs_as(running=False), "the app has 0 running containers here"),
        (_runs_as(networks=(SHARED,)), "isn't on the client's own network"),
        (_runs_as(image=f"{OLD}:latest"), "doesn't say the one full commit"),
        (_dockerfile(b"RUN --mount=type=cache,target=/x true\n"), "can't build the app's Docker"),
        (_dockerfile(b"ARG THEIRS\n", THEIRS="x"), "the Dockerfile takes as an ARG: THEIRS"),
        (
            _has("ALONE", is_buildtime=True, is_runtime=False),
            "variables for the build alone, which the landlord's doesn't get: ALONE",
        ),
        (lambda m: m.coolify.hides.add("THEME"), "value the hosting hides: THEME"),
        (_has("LOCKED", is_shown_once=True), "value the hosting hides: LOCKED"),
        (_no_room, "no room for a second copy"),
        (_keeps_an_ask_off_branch, "isn't on its branch"),
        (_has_settings(is_preview_deployments_enabled=True), "is_preview_deployments_enabled"),
        (lambda m: m.coolify.tasks.update({OLD: [{"name": "x"}]}), "scheduled tasks"),
        (_is_set(pre_deployment_command=f"x {VALUE_MARK}"), "pre_deployment_command"),
        (_is_set(post_deployment_command=f"x {VALUE_MARK}"), "post_deployment_command"),
        (_has_settings(is_container_label_readonly_enabled=False), "is_container_label_readonly"),
        (_is_set(custom_docker_run_options=f"--privileged {VALUE_MARK}"), "custom_docker_run"),
        (_is_set(git_repository="made-up-owner/b-web"), "repository isn't on the client's list"),
        (_is_set(fqdn="https://web-b.example.test"), "isn't among the client's public names"),
        (_has_a_stranger, "that no move of the app made"),
    ],
)
def test_what_a_move_would_lose_or_couldnt_run_is_refused_and_changes_nothing(
    moving, given, reason
):
    given(moving)
    said = moving.refused()
    assert reason in said
    assert VALUE_MARK not in said


def test_every_reason_is_said_at_once(moving):
    moving.coolify.storages[OLD] = STORAGE
    moving.coolify.hides.add("THEME")
    _stands(moving, health="unhealthy")
    said = moving.refused()
    for each in ("storage of its own", "the hosting hides", "isn't healthy"):
        assert each in said


@pytest.mark.parametrize(
    ("named", "reason"),
    [
        ({"client": "client-b"}, NOT_THE_CLIENTS),
        ({"app": OTHERS_NAME}, NOT_THE_CLIENTS),
        ({"app": "no-such-app"}, NOT_THE_CLIENTS),
        ({"app": DATABASES_NAME}, "it's the client's database"),
        ({"client": "client-z"}, "doesn't name the client"),
    ],
)
def test_an_app_that_isnt_the_clients_is_refused(moving, named, reason):
    assert reason in moving.refused(**named)


def test_a_change_manager_is_refused(moving):
    journal = moving.running.launches.journal
    journal.write_created("cm-a", created_record("client-a", CHANGE_MANAGER, "cmuuida1", 1, 1))
    assert "it's the client's change-manager" in moving.refused(app="cm-a")


def test_an_app_that_the_landlord_builds_already_is_refused(moving):
    moving.moved()
    (moving.state / "build-moves" / f"client-a.{NAME}.json").unlink()
    moving.docker.builds.clear()
    assert "the landlord builds the app already" in moving.refused()


def test_an_app_that_the_list_gives_by_hand_is_refused_with_what_to_do(moving):
    listed = moving.folder / "clients.toml"
    given = listed.read_text()
    assert "[clients.client-a.apps]" in given
    listed.write_text(
        given.replace(
            "[clients.client-a.apps]", '[clients.client-a.apps]\nby-hand-app = "byhanda1"'
        )
    )
    said = moving.refused(app="by-hand-app")
    assert "by hand" in said
    assert "docs/operations/move-to-the-landlords-build.md" in said


def test_an_app_whose_takeover_is_still_under_way_is_refused(moving):
    moving.was_taken_over()
    place_move(moving.state, json.loads(_takeover(moving)) | {"state": "moving"})
    assert "its takeover's move, or the put-back of it, is under way" in moving.refused()


def _takeover(moving):
    return (moving.state / "moves" / f"client-a.{OLD}.json").read_text()


@pytest.mark.parametrize("what", ["storages", "envs", "scheduled-tasks", "destinations", OLD])
def test_what_cant_be_read_is_couldnt_check(moving, what):
    moving.coolify.failing.add(("GET", what))
    assert "500" in moving.refused(Answer.COULDNT_CHECK)


def test_an_address_that_doesnt_answer_is_couldnt_check(moving):
    moving.broken.add(OLD)
    assert "answered 500" in moving.refused(Answer.COULDNT_CHECK)


def test_code_that_cant_be_read_is_couldnt_check(moving, monkeypatch):
    def failing(*given, **named):
        raise VendorFailed("made up")

    monkeypatch.setattr(moving.code, "tree", failing)
    assert "its build couldn't be checked" in moving.refused(Answer.COULDNT_CHECK)


def test_with_no_build_limits_set_nothing_is_moved(moving):
    moving.running.served = replace(moving.running.served, migrations=None)
    assert "no build limits set" in moving.refused()


def test_a_damaged_record_of_a_takeovers_move_is_never_taken_as_none(moving):
    place_move(moving.state, "{", name=f"client-a.{OLD}")
    assert "record is damaged" in moving.refused()


def test_a_way_back_is_refused_while_another_commit_deploys(moving):
    moving.moved()
    container = moving.coolify.newest(moving.new)
    second = replace(moving.docker.hosted[container], id="0d" * 32, image=f"x:{OTHER_COMMIT}")
    moving.docker.hosted["0d" * 32] = second
    before = moving.everything()
    result = moving.put_back()
    assert result.answer is Answer.COULDNT_CHECK
    assert "more than one commit" in result.reason
    assert moving.everything() == before


def test_a_record_of_another_takeover_doesnt_hold_the_move(moving):
    place_move(moving.state, move_record("moving", resources=[]))
    assert move_record()["app"] != OLD
