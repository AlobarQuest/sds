"""The commands the npm toolchain module declares a model may run, and the allowed commands a
member's picks give (D-166)."""

import pytest

from sds.checks.result import Answer
from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands, check
from sds.modules.toolchain.npm_commands import (
    DECLARED,
    MIGRATIONS,
    NotDeclaredCommandsError,
    allowed_commands,
    migration_command,
)

TEST = AllowedCommand(("npm", "test"), paths=False)
BUILD = AllowedCommand(("npm", "run", "build"), paths=False)
LINT = AllowedCommand(("npm", "run", "lint"), paths=False)
# Distinctive, so a test can show a refusal repeats no pick.
MARKED = "marked-pick"


def test_the_module_declares_test_build_and_lint_exactly():
    assert dict(DECLARED) == {"test": TEST, "build": BUILD, "lint": LINT}


@pytest.mark.parametrize(("pick", "command"), [("test", TEST), ("build", BUILD), ("lint", LINT)])
def test_each_declared_pick_gives_its_exact_command(pick, command):
    assert allowed_commands((pick,)) == AllowedCommands((command,))


def test_picks_keep_their_order():
    assert allowed_commands(("lint", "test", "build")).entries == (LINT, TEST, BUILD)
    assert allowed_commands(("build", "lint")).entries == (BUILD, LINT)


def test_no_pick_gives_no_allowed_command():
    assert allowed_commands(()) == AllowedCommands(())


@pytest.mark.parametrize("wrong", [MARKED, "", "Test", "test ", "npm test", "install"])
def test_an_undeclared_pick_is_refused_without_repeating_it(wrong):
    with pytest.raises(NotDeclaredCommandsError) as refused:
        allowed_commands(("test", wrong))
    assert MARKED not in str(refused.value)
    if wrong.strip():
        assert wrong.strip() not in str(refused.value)


def test_a_pick_given_twice_is_refused():
    with pytest.raises(NotDeclaredCommandsError):
        allowed_commands(("test", "build", "test"))


@pytest.mark.parametrize("wrong", [["test"], "test", {"test"}, None, b"test"])
def test_picks_that_arent_a_tuple_are_refused(wrong):
    with pytest.raises(NotDeclaredCommandsError):
        allowed_commands(wrong)


@pytest.mark.parametrize("wrong", [None, 1, b"test", ("test",), ["test"]])
def test_a_pick_that_isnt_text_is_refused(wrong):
    with pytest.raises(NotDeclaredCommandsError):
        allowed_commands(("build", wrong))


def test_the_refusal_is_a_value_error():
    assert issubclass(NotDeclaredCommandsError, ValueError)


def test_an_allowed_command_passes_the_check():
    allowed = allowed_commands(("test", "build"))
    for asked in (["npm", "test"], ["npm", "run", "build"]):
        assert check(allowed, asked).result.answer is Answer.PASSED


@pytest.mark.parametrize(
    "asked",
    [
        ["npm", "test", "--watch"],
        ["npm", "install", "x"],
        ["sh", "-c", "npm test"],
        ["npm", "run", "lint"],
    ],
)
def test_a_command_outside_the_picks_fails_the_check(asked):
    assert check(allowed_commands(("test", "build")), asked).result.answer is Answer.FAILED


def test_the_module_declares_one_migration_command_exactly():
    assert dict(MIGRATIONS) == {"migrate": ("npm", "run", "migrate")}
    assert migration_command("migrate") == ("npm", "run", "migrate")


@pytest.mark.parametrize("wrong", [MARKED, "", "test", "Migrate", ("migrate",), None])
def test_an_undeclared_migration_pick_is_refused_without_repeating_it(wrong):
    with pytest.raises(NotDeclaredCommandsError) as refused:
        migration_command(wrong)
    assert MARKED not in str(refused.value)
