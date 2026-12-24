"""The takeover's command as a person runs it: what it's given is checked before anything is
reached, each answer has its own exit code, and a request to end is taken as an interruption."""

import os
import signal
from dataclasses import replace

import pytest

from sds.checks.result import Answer, Result
from sds.landlord import take_over as command
from sds.landlord.server import ASK_PATHS
from tests.landlord.conftest import log_lines
from tests.landlord.test_settings import GOOD

GIVEN = ["--client", "client-a", "--app", "newappuuid1", "--database", "db1", "--database", "db2"]


def said(capsys):
    [line] = log_lines(capsys.readouterr())
    return line["answer"], line["reason"]


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (Result("made up", Answer.PASSED), 0),
        (Result("made up", Answer.FAILED, "made-up reason"), 1),
        (Result("made up", Answer.COULDNT_CHECK, "made-up reason"), 3),
    ],
)
def test_each_answer_has_its_exit_code_and_its_words(monkeypatch, capsys, result, code):
    asked = []
    monkeypatch.setattr(command, "take_over", lambda *given: asked.append(given[-1]) or result)
    assert command.main(GIVEN, GOOD) == code
    assert said(capsys) == (result.answer.value, result.reason)
    assert asked == [command.Asked("client-a", "newappuuid1", ("db1", "db2"))]


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        GIVEN[:2],
        [*GIVEN, "--database", "db1"],
        [*GIVEN, "--database", "newappuuid1"],
        [*GIVEN, "--database", "../containers/other"],
        ["--client", "Client A", *GIVEN[2:]],
    ],
)
def test_what_isnt_of_its_shape_is_couldnt_check_and_nothing_is_reached(
    monkeypatch, capsys, arguments
):
    monkeypatch.setattr(command, "take_over", lambda *given: pytest.fail("it was reached"))
    assert command.main(arguments, GOOD) == 3
    assert said(capsys)[0] == "couldn't check"


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_request_to_end_is_an_interruption_and_its_said(monkeypatch, capsys, number):
    before = signal.getsignal(number)
    monkeypatch.setattr(command, "take_over", lambda *given: os.kill(os.getpid(), number))
    assert command.main(GIVEN, GOOD) == 3
    assert said(capsys) == ("couldn't check", "it was interrupted")
    assert signal.getsignal(number) is before


def test_with_no_backups_set_a_database_cant_be_proven(taking):
    taking.landlord = replace(taking.landlord, backups=None)
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "no backups set" in result.reason
    assert taking.docker.ran_in == []


def test_no_ask_reaches_it():
    assert not [path for path in ASK_PATHS if "take" in path]
