"""Rule 23: no variable's value, credential, or vendor's text reaches the move's record, any other
file the landlord keeps, its answer, or its log, when it fails as well."""

import pytest

from sds.checks.result import Answer
from tests.landlord.move_build.conftest import NAME, OLD, VALUE_MARK, variable


def _everything_said(moving, capfd, *results):
    files = [path.read_text() for path in moving.state.rglob("*") if path.is_file()]
    captured = capfd.readouterr()
    return "\n".join([*files, *map(repr, results), captured.out, captured.err])


def test_rule_23_a_move_and_its_way_back_say_no_value(moving, capfd):
    moving.coolify.variables[OLD].append(variable("FOR_BOTH", VALUE_MARK, is_buildtime=True))
    said = _everything_said(moving, capfd, moving.move(), moving.show(), moving.put_back())
    assert "what the move to the landlord's build will do" in said
    assert "what the way back from the landlord's build will do" in said
    assert "FOR_BOTH" in said
    assert VALUE_MARK not in said
    assert "made-up-token" not in said


@pytest.mark.parametrize(
    "fails",
    [
        ("GET", "envs"),
        ("POST", "dockerimage"),
        ("PATCH", "bulk"),
        ("PATCH", "newapp1"),
        ("POST", "deploy"),
        ("POST", "stop"),
        ("PATCH", OLD),
    ],
)
def test_rule_23_a_failure_says_no_value(moving, capfd, fails):
    moving.coolify.failing.add(fails)
    result = moving.move()
    assert result.answer is Answer.COULDNT_CHECK
    assert VALUE_MARK not in _everything_said(moving, capfd, result)


def test_rule_23_variables_that_didnt_come_over_are_said_by_name_alone(moving, capfd, monkeypatch):
    sets = moving.coolify._sets
    monkeypatch.setattr(
        moving.coolify,
        "_sets",
        lambda uuid, given: sets(uuid, [each | {"value": f"{VALUE_MARK}!"} for each in given]),
    )
    result = moving.move()
    assert result.answer is Answer.FAILED
    assert "THEME" in result.reason
    assert VALUE_MARK not in _everything_said(moving, capfd, result)
    assert moving.serving() == [OLD]


def test_rule_23_no_build_is_given_a_value(moving):
    moving.moved()
    [built] = moving.docker.builds
    assert VALUE_MARK not in repr(built)
    assert VALUE_MARK not in repr(moving.steps.landlord.hosting.copied_variables(OLD))
    assert VALUE_MARK not in (moving.state / "build-moves" / f"client-a.{NAME}.json").read_text()
