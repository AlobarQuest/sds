"""Rule 30, the model station's part: a command a model asked for arrives from outside SDS, so its
shape is checked by the landlord contract's own check before it's compared. A command of another
shape is couldn't check, never allowed."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_launch_run import LONGEST_ARGUMENT, MOST_ARGUMENTS
from sds.modules.model_station.allowed_commands import (
    NOT_A_COMMAND,
    AllowedCommand,
    AllowedCommands,
    check,
)
from tests.modules.model_station.conftest import ALLOWED, FORMAT, TEST

WIDE = AllowedCommands((AllowedCommand(("x",), paths=True),))

SHAPES = {
    "text": "uv run pytest",
    "bytes": b"uv",
    "none": None,
    "a mapping": {"uv": "run"},
    "a set": {"uv"},
    "a non-text": ("uv", "run", 1),
    "bytes inside": ("uv", b"run"),
    "empty": (),
    "an empty first argument": ("", "run"),
    "a NUL": (*FORMAT, "a\x00b"),
    "an argument too long": (*FORMAT, "a" * (LONGEST_ARGUMENT + 1)),
    "too many arguments": ("x", *["a"] * MOST_ARGUMENTS),
    "text UTF-8 can't encode": (*FORMAT, "a\ud800"),
}


@pytest.mark.parametrize("asked", SHAPES.values(), ids=SHAPES.keys())
def test_rule_30_a_command_of_another_shape_is_couldnt_check(asked):
    for allowed in (ALLOWED, WIDE):
        checked = check(allowed, asked)
        assert checked.result.answer is Answer.COULDNT_CHECK
        assert checked.result.reason == NOT_A_COMMAND
        assert checked.command is None


def test_rule_30_the_longest_command_the_contract_allows_is_compared():
    longest = ("x", *["a" * LONGEST_ARGUMENT] * (MOST_ARGUMENTS - 1))
    assert check(WIDE, longest).result.answer is Answer.PASSED
    assert check(ALLOWED, longest).result.answer is Answer.FAILED


def test_rule_30_a_command_given_as_a_list_is_compared():
    assert check(ALLOWED, list(TEST)).result.answer is Answer.PASSED
