"""What changed on the application that serves, between two runs of a move to the landlord's build
or of its way back: the other one has it too, and its container as well, before it takes over."""

import pytest

from sds.checks.result import Answer
from tests.landlord.move_build.conftest import NAME, OLD, Killed, variable

# Each setting that Coolify can hold as empty.
ONCE_SET = {
    "limits_cpuset": "0-1",
    "custom_docker_run_options": "--add-host web-a.example.test:10.240.250.254",
    "health_check_response_text": "made-up",
    "health_check_port": "3000",
    "health_check_command": "made-up",
}


def _cleared(moving):
    moving.coolify.apps[OLD].update(dict.fromkeys(ONCE_SET))


def _has_none_of_them(moving):
    new = moving.coolify.apps[moving.new]
    assert {key: new[key] for key in ONCE_SET} == dict.fromkeys(ONCE_SET)


def test_settings_cleared_after_a_move_stopped_part_way_are_cleared_on_the_new_one(moving):
    moving.coolify.apps[OLD].update(ONCE_SET)
    moving.coolify.unhealthy.add("newapp1")
    assert moving.move().answer is Answer.COULDNT_CHECK
    assert moving.coolify.apps["newapp1"]["limits_cpuset"] == "0-1"
    moving.coolify.unhealthy.clear()
    _cleared(moving)
    assert moving.move().answer is Answer.PASSED
    _has_none_of_them(moving)


def test_settings_cleared_after_a_way_back_are_cleared_by_the_next_move(moving):
    moving.coolify.apps[OLD].update(ONCE_SET)
    moving.moved()
    assert moving.put_back().answer is Answer.PASSED
    _cleared(moving)
    assert moving.move().answer is Answer.PASSED
    _has_none_of_them(moving)


def test_a_setting_that_cant_be_cleared_holds_the_move_by_its_name(moving, monkeypatch):
    moving.coolify.apps[OLD].update(ONCE_SET)
    moving.moved()
    assert moving.put_back().answer is Answer.PASSED
    _cleared(moving)
    changes = moving.coolify._changes
    monkeypatch.setattr(
        moving.coolify,
        "_changes",
        lambda uuid, given: changes(uuid, {k: v for k, v in given.items() if v is not None}),
    )
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "limits_cpuset" in result.reason
    assert moving.serving() == [OLD]


@pytest.mark.parametrize("what", ["variable", "setting"])
def test_a_new_application_that_runs_already_is_started_again_with_what_changed(moving, what):
    moving.broken.add("newapp1")
    assert moving.move().answer is Answer.COULDNT_CHECK
    assert "newapp1" in moving.serving()
    before = moving.coolify.newest("newapp1")
    moving.broken.clear()
    if what == "variable":
        moving.coolify.variables[OLD].append(variable("LATER", "made-up"))
    else:
        moving.coolify.apps[OLD]["limits_cpuset"] = "0-1"
    assert moving.move().answer is Answer.PASSED
    assert moving.coolify.newest(moving.new) != before
    assert moving.gaps == []


def test_an_old_application_that_runs_already_is_started_again_on_the_way_back(moving):
    moving.moved()
    moving.broken.add(OLD)
    assert moving.put_back().answer is Answer.COULDNT_CHECK
    before = moving.coolify.newest(OLD)
    moving.broken.clear()
    moving.coolify.variables[moving.new].append(variable("LATER", "made-up"))
    assert moving.put_back().answer is Answer.PASSED
    assert moving.values(OLD)["LATER"] == "made-up"
    assert moving.coolify.newest(OLD) != before
    assert moving.gaps == []


def test_what_takes_over_isnt_stopped_for_a_change_unless_the_other_serves(moving):
    moving.broken.add("newapp1")
    assert moving.move().answer is Answer.COULDNT_CHECK
    moving.broken.clear()
    moving.old_runs_as(running=False)
    moving.coolify.variables[OLD].append(variable("LATER", "made-up"))
    assert moving.move().answer is not Answer.PASSED
    assert moving.serving() == ["newapp1"]


def test_a_move_killed_as_its_stop_ends_doesnt_rest_with_a_stop_under_way(moving, monkeypatch):
    written = moving.running.launches.journal.write_build_move

    def killed(client, app, record):
        if stops and record["stopping"] is None:
            monkeypatch.undo()
            raise Killed
        stops.extend([record["stopping"]] if record["stopping"] else [])
        written(client, app, record)

    stops: list[str] = []
    monkeypatch.setattr(moving.running.launches.journal, "write_build_move", killed)
    with pytest.raises(Killed):
        moving.move()
    assert moving.record()["stopping"] == OLD
    assert moving.move().answer is Answer.PASSED
    assert (moving.record()["app"], moving.record()["stopping"]) == (NAME, None)
