"""The command as the Warden runs it: what it's given is checked before anything is reached, and
each answer has its exit code."""

import pytest

from sds.checks.result import Answer, Result
from sds.landlord import move_app, move_build
from sds.landlord.server import ASK_PATHS
from tests.landlord.conftest import log_lines
from tests.landlord.test_settings import GOOD

OF_THE_APP = ["--client", "client-a", "--app", "shop-web"]


@pytest.mark.parametrize("what", ["move", "put-back", "show"])
@pytest.mark.parametrize(
    ("result", "code"),
    [
        (Result("made up", Answer.PASSED), 0),
        (Result("made up", Answer.FAILED, "made-up reason"), 1),
        (Result("made up", Answer.COULDNT_CHECK, "made-up reason"), 3),
    ],
)
def test_each_answer_has_its_exit_code_and_its_words(monkeypatch, capsys, what, result, code):
    asked = []
    monkeypatch.setattr(
        move_app, "answered", lambda steps, check, *all, **more: asked.append(check) or result
    )
    assert move_build.main([what, *OF_THE_APP], GOOD) == code
    [line] = log_lines(capsys.readouterr())
    assert line["event"] == "move to the landlord's build ended"
    assert (line["answer"], line["reason"]) == (result.answer.value, result.reason)
    assert asked == [move_build.CHECKS[what]]


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["another", *OF_THE_APP],
        ["move"],
        ["move", *OF_THE_APP[:2]],
        ["move", *OF_THE_APP, "--not-answering"],
        ["show", *OF_THE_APP[:3], "../other"],
        ["put-back", "--client", "Client A", *OF_THE_APP[2:]],
    ],
)
def test_what_isnt_of_its_shape_is_couldnt_check_and_nothing_is_reached(
    monkeypatch, capsys, arguments
):
    monkeypatch.setattr(move_app, "answered", lambda *all, **more: pytest.fail("it was reached"))
    assert move_build.main(arguments, GOOD) == 3
    [line] = log_lines(capsys.readouterr())
    assert line["answer"] == "couldn't check"


@pytest.mark.parametrize("option", [[], ["--not-answering"]])
def test_a_way_back_is_given_what_the_warden_gave(monkeypatch, option):
    given = []
    monkeypatch.setattr(move_build, "put_back", lambda steps, **named: given.append(named))
    monkeypatch.setattr(
        move_app,
        "answered",
        lambda steps, check, act, **more: act(steps) or Result("made up", Answer.PASSED),
    )
    assert move_build.main(["put-back", *OF_THE_APP, *option], GOOD) == 0
    assert given == [{"client": "client-a", "app": "shop-web", "not_answering": option != []}]


def test_no_ask_reaches_it():
    assert not [path for path in ASK_PATHS if {"move", "put-back", "show"} & set(path.split("/"))]


def test_it_never_runs_beside_another_command_that_moves_an_app(moving):
    def beside(steps):
        assert moving.move().answer is Answer.COULDNT_CHECK
        return "made up"

    result = move_app.answered(moving.steps, "made up", beside, only_reads=False)
    assert result.answer is Answer.PASSED
    assert moving.hand.did == []
