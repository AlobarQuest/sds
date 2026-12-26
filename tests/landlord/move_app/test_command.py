"""The command as the Warden runs it: what it's given is checked before anything is reached, each
answer has its exit code, and a request to end is an interruption."""

import json
import os
import signal

import pytest

from sds.checks.result import Answer, Result
from sds.landlord import move_app as command
from sds.landlord.server import ASK_PATHS
from tests.landlord.conftest import log_lines
from tests.landlord.move_app.test_rule_30 import APPROVED
from tests.landlord.test_settings import GOOD

BACK = ["put-back", "--client", "client-a", "--app", "newappuuid1"]


def given(approval=None):
    return lambda: json.dumps(approval or APPROVED).encode()


def said(capsys):
    [line] = log_lines(capsys.readouterr())
    assert line["event"] == "takeover move ended"
    return line["answer"], line["reason"]


@pytest.mark.parametrize("arguments", [["move"], BACK])
@pytest.mark.parametrize(
    ("result", "code"),
    [
        (Result("made up", Answer.PASSED), 0),
        (Result("made up", Answer.FAILED, "made-up reason"), 1),
        (Result("made up", Answer.COULDNT_CHECK, "made-up reason"), 3),
    ],
)
def test_each_answer_has_its_exit_code_and_its_words(monkeypatch, capsys, arguments, result, code):
    asked = []
    monkeypatch.setattr(command, "run", lambda steps, what, act: asked.append(what) or result)
    assert command.main(arguments, GOOD, given()) == code
    assert said(capsys) == (result.answer.value, result.reason)
    assert asked == [arguments[0]]


@pytest.mark.parametrize(
    ("arguments", "approval"),
    [
        ([], None),
        (["another"], None),
        (["move", "--client", "client-a"], None),
        (["move"], {"client": "client-a"}),
        (BACK[:3], None),
        ([*BACK[:-1], "../other"], None),
        (["put-back", "--client", "Client A", "--app", "newappuuid1"], None),
    ],
)
def test_what_isnt_of_its_shape_is_couldnt_check_and_nothing_is_reached(
    monkeypatch, capsys, arguments, approval
):
    monkeypatch.setattr(command, "run", lambda *all: pytest.fail("it was reached"))
    assert command.main(arguments, GOOD, given(approval)) == 3
    assert said(capsys)[0] == "couldn't check"


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_request_to_end_is_an_interruption_and_its_said(monkeypatch, capsys, number):
    monkeypatch.setattr(command, "run", lambda *all: os.kill(os.getpid(), number))
    assert command.main(["move"], GOOD, given()) == 3
    assert said(capsys) == ("couldn't check", "it was interrupted; run it again")


def test_no_ask_reaches_it():
    assert not [path for path in ASK_PATHS if {"move", "put-back"} & set(path.split("/"))]
