"""Rule 23, the model station's part: a model can put anything in a command, so no refusal, reason,
or `repr` of an answer repeats any argument of the command it asked for; and each adapter's
credential goes from the store to the request or the child alone, never to an argument, a log, or
the record."""

import pytest
from structlog.testing import capture_logs

from sds.checks.result import Answer
from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands, check
from sds.modules.model_station.anthropic_api import KEY_HEADER
from sds.modules.model_station.claude_subscription import TOKEN_VARIABLE
from sds.orchestrator.budget import Budget
from tests.make.change.conftest import ChangeFlow
from tests.modules.model_station.conftest import (
    ALLOWED,
    FORMAT,
    TEST,
    Cli,
    Sender,
    api,
    secret_shaped,
    subscription,
)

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


def _never_in_the_logs_or_the_record(model):
    """Run Make for a change through `model`, and give everything the logs and the record hold. The
    budget's cost leaves room for a send, counted in cents or in tokens."""
    flow = ChangeFlow(model)
    flow.budget = Budget(attempts=3, cost=1_000_000)
    with capture_logs() as logs:
        flow.run_at_make()
    return f"{logs!r} {flow.record.kept!r}"


def test_rule_23_the_api_key_goes_only_in_its_own_header():
    sender = Sender()
    held = _never_in_the_logs_or_the_record(api(sender))

    assert sender.sent
    for _, url, headers, body in sender.sent:
        assert SECRET not in f"{url} {body!r}"
        assert [name for name, value in headers.items() if SECRET in value] == [KEY_HEADER]
    assert SECRET not in held


def test_rule_23_the_subscription_token_goes_only_in_the_childs_environment():
    cli = Cli()
    held = _never_in_the_logs_or_the_record(subscription(cli))

    assert cli.runs
    for arguments, given, environment, _ in cli.runs:
        assert SECRET not in f"{arguments!r} {given!r}"
        assert [name for name, value in environment.items() if SECRET in value] == [TOKEN_VARIABLE]
    assert SECRET not in held
