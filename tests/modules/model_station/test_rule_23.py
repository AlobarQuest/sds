"""Rule 23, the model station's part: a model can put anything in a command, so no refusal, reason,
or `repr` of an answer repeats any argument of the command it asked for."""

import pytest

from sds.checks.result import Answer
from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands, check
from tests.modules.model_station.conftest import ALLOWED, FORMAT, TEST, secret_shaped

SECRET = secret_shaped()


def _asked() -> list[tuple[object, ...]]:
    return [
        (*TEST, SECRET),
        (SECRET,),
        (*FORMAT, "a.py", f"-{SECRET}"),
        (*FORMAT, f"/{SECRET}"),
        (*FORMAT, f"{SECRET}/../x"),
        (*FORMAT, f"a\\{SECRET}"),
        (*FORMAT, SECRET, 1),
        (*FORMAT, SECRET + "\x00"),
        (*FORMAT, SECRET + "\ud800"),
        (SECRET * 200,),
    ]


@pytest.mark.parametrize("asked", _asked())
def test_rule_23_no_refusal_reason_or_repr_repeats_an_argument(asked):
    checked = check(ALLOWED, asked)
    assert checked.result.answer is not Answer.PASSED
    shown = f"{checked!r} {checked.result} {checked.result!r}"
    assert SECRET not in shown
    assert SECRET[:8] not in shown


def test_rule_23_an_allowed_answers_repr_repeats_no_argument():
    allowed = AllowedCommands((AllowedCommand(FORMAT, paths=True),))
    checked = check(allowed, (*FORMAT, SECRET))
    assert checked.result.answer is Answer.PASSED
    assert SECRET not in repr(checked)
