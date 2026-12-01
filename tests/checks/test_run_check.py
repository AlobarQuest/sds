import subprocess
import sys

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import CouldntCheckError, Found, run_check


def test_something_examined_and_nothing_wrong_is_passed():
    result = run_check("a", lambda: Found(2, "files"))
    assert (result.check, result.answer, result.examined) == ("a", Answer.PASSED, "2 files")


def test_a_problem_is_failed_even_when_something_could_not_be_checked():
    result = run_check("a", lambda: Found(2, "files", ("bad.py",), ("unread.py",)))
    assert (result.answer, result.reason) == (Answer.FAILED, "bad.py; unread.py")


def test_something_unchecked_is_couldnt_check():
    result = run_check("a", lambda: Found(2, "files", unchecked=("unread.py",)))
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, "unread.py")


def test_an_empty_input_is_couldnt_check():
    result = run_check("a", lambda: Found(0, "files"))
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, "examined no files")


@pytest.mark.parametrize(
    "error",
    [
        CouldntCheckError("why"),
        CouldntCheckError(),
        CouldntCheckError(" "),
        RuntimeError("why"),
        FileNotFoundError("tool"),
        TimeoutError(),
        subprocess.TimeoutExpired("tool", 1),
        SystemExit(0),
    ],
)
def test_an_error_in_a_check_is_couldnt_check_with_a_reason(error):
    def check():
        raise error

    result = run_check("a", check)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason


def test_the_reason_keeps_the_error():
    def check() -> Found:
        return Found(1 // 0, "files")

    expected = "ZeroDivisionError: integer division or modulo by zero"
    assert run_check("a", check).reason == expected


@pytest.mark.parametrize("returned", [None, True, "passed", Answer.PASSED])
def test_a_check_that_returns_something_else_is_couldnt_check(returned):
    assert run_check("a", lambda: returned).answer is Answer.COULDNT_CHECK


def test_a_check_that_exits_does_not_end_the_run():
    assert run_check("a", lambda: sys.exit(0)).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize(
    "found",
    [
        Found(1, "tests", notes=("a line",)),
        Found(1, "tests", ("bad",), notes=("a line",)),
        Found(1, "tests", unchecked=("unread",), notes=("a line",)),
        Found(0, "tests", notes=("a line",)),
    ],
)
def test_notes_are_kept_whatever_the_answer(found):
    assert run_check("a", lambda: found).notes == ("a line",)
