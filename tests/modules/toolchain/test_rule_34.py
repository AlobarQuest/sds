"""Rule 34, the npm toolchain module's part: a model at Make runs only the commands its work allows.
The allowed commands are built only from the member's picks and the module's declaration: the
function takes no other input, the declaration can't be changed at run time, and nothing a model
returns names a command that isn't declared."""

import inspect
from collections.abc import MutableMapping
from dataclasses import FrozenInstanceError
from typing import cast

import pytest

from sds.checks.result import Answer
from sds.modules.model_station.allowed_commands import AllowedCommand, check
from sds.modules.toolchain import npm_commands
from sds.modules.toolchain.npm_commands import (
    DECLARED,
    MIGRATIONS,
    NotDeclaredCommandsError,
    allowed_commands,
)


def test_rule_34_the_allowed_commands_take_the_picks_and_nothing_else():
    assert list(inspect.signature(allowed_commands).parameters) == ["picks"]


def test_rule_34_the_declaration_cant_be_added_to_at_run_time():
    with pytest.raises(TypeError):
        writable = cast("MutableMapping[str, AllowedCommand]", DECLARED)
        writable["sh"] = AllowedCommand(("sh", "-c", "anything"), paths=False)
    assert "sh" not in DECLARED


def test_rule_34_the_module_holds_no_mapping_that_could_change_the_declaration():
    held = {name: value for name, value in vars(npm_commands).items() if not name.startswith("__")}
    assert not any(isinstance(value, dict) for value in held.values())


def test_rule_34_a_declared_command_cant_be_changed():
    with pytest.raises(FrozenInstanceError):
        setattr(DECLARED["test"], "lead", ("sh",))


@pytest.mark.parametrize(
    "from_a_model",
    [("sh", "-c", "anything"), "npm install x", "npm test --watch", "test --watch", "ALL"],
)
def test_rule_34_a_command_a_model_names_isnt_a_pick(from_a_model):
    with pytest.raises(NotDeclaredCommandsError):
        allowed_commands(("test", from_a_model))


def test_rule_34_every_pick_together_allows_only_the_declared_commands():
    allowed = allowed_commands(tuple(DECLARED))
    assert set(allowed.entries) == set(DECLARED.values())
    for asked in (["npm", "install", "x"], ["sh", "-c", "npm test"], ["npm", "test", "--watch"]):
        assert check(allowed, asked).result.answer is Answer.FAILED


def test_rule_34_a_migration_command_is_never_one_a_model_may_run():
    leads = {each.lead for each in DECLARED.values()}
    assert leads.isdisjoint(MIGRATIONS.values())
    for pick in MIGRATIONS:
        with pytest.raises(NotDeclaredCommandsError):
            allowed_commands((pick,))
    allowed = allowed_commands(tuple(DECLARED))
    for command in MIGRATIONS.values():
        assert check(allowed, list(command)).result.answer is Answer.FAILED


def test_rule_34_the_migration_declaration_cant_be_added_to_at_run_time():
    with pytest.raises(TypeError):
        cast("MutableMapping[str, tuple[str, ...]]", MIGRATIONS)["sh"] = ("sh", "-c", "x")
