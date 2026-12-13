"""The commands a work allows, and the check of one command a model asked for against them."""

import pytest

from sds.checks.result import Answer
from sds.modules.model_station.allowed_commands import (
    AllowedCommand,
    AllowedCommands,
    NotAnAllowedCommandError,
    check,
)
from tests.modules.model_station.conftest import ALLOWED, FORMAT, TEST


def test_an_exact_command_is_allowed_and_given_as_a_tuple():
    checked = check(ALLOWED, list(TEST))
    assert checked.result.answer is Answer.PASSED
    assert checked.command == TEST
    assert type(checked.command) is tuple


def test_the_exact_command_with_one_more_argument_is_refused():
    checked = check(ALLOWED, [*TEST, "tests"])
    assert checked.result.answer is Answer.FAILED
    assert checked.command is None


@pytest.mark.parametrize("paths", [("src/a.py",), ("src/a.py", "b.py", "./c/d.py")])
def test_a_lead_with_one_or_more_paths_is_allowed(paths):
    checked = check(ALLOWED, (*FORMAT, *paths))
    assert checked.result.answer is Answer.PASSED
    assert checked.command == (*FORMAT, *paths)


def test_a_lead_that_takes_paths_with_no_path_is_refused():
    assert check(ALLOWED, FORMAT).result.answer is Answer.FAILED


@pytest.mark.parametrize("path", ["-x", "--config=a", "/etc/x", "a/../b", "..", "a\\b", ""])
def test_a_bad_path_is_refused(path):
    checked = check(ALLOWED, (*FORMAT, "src/a.py", path))
    assert checked.result.answer is Answer.FAILED
    assert checked.command is None


@pytest.mark.parametrize(
    "asked",
    [
        ("UV", "run", "pytest"),
        ("uv", "run", "Pytest"),
        ("uv", "run", "pytest "),
        ("uv", "run", "pytestx"),
        ("uv", "run", "pyt"),
        ("uv", "run", "ruff", "formatx", "a.py"),
        ("uv run pytest",),
    ],
)
def test_a_lead_that_differs_by_case_or_a_character_is_refused(asked):
    assert check(ALLOWED, asked).result.answer is Answer.FAILED


def test_nothing_allowed_refuses_every_command():
    assert check(AllowedCommands(()), TEST).result.answer is Answer.FAILED


@pytest.mark.parametrize("lead", [TEST, list(TEST)])
def test_a_lead_is_kept_as_a_tuple(lead):
    assert AllowedCommand(lead, paths=False).lead == TEST


@pytest.mark.parametrize("lead", [(), [], ("",), ("a\x00",), "uv", ("uv", 1)])
def test_a_bad_lead_is_refused_at_construction(lead):
    with pytest.raises(NotAnAllowedCommandError):
        AllowedCommand(lead, paths=False)


@pytest.mark.parametrize("paths", [None, 1, "yes"])
def test_paths_that_isnt_true_or_false_is_refused_at_construction(paths):
    with pytest.raises(NotAnAllowedCommandError):
        AllowedCommand(TEST, paths=paths)


def test_a_duplicate_entry_is_refused():
    with pytest.raises(NotAnAllowedCommandError):
        AllowedCommands((AllowedCommand(TEST, paths=False), AllowedCommand(TEST, paths=False)))


def test_the_same_lead_with_and_without_paths_is_two_entries():
    allowed = AllowedCommands((AllowedCommand(TEST, paths=False), AllowedCommand(TEST, paths=True)))
    assert check(allowed, TEST).result.answer is Answer.PASSED
    assert check(allowed, (*TEST, "tests")).result.answer is Answer.PASSED


@pytest.mark.parametrize("entries", [[AllowedCommand(TEST, paths=False)], (TEST,)])
def test_entries_that_arent_a_tuple_of_allowed_commands_are_refused(entries):
    with pytest.raises(NotAnAllowedCommandError):
        AllowedCommands(entries)


def test_a_refusal_is_a_value_error():
    assert issubclass(NotAnAllowedCommandError, ValueError)
