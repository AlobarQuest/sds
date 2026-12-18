"""The adapter for the Warden's Claude subscription: Claude Code, headless, with every tool off."""

import json

import pytest

from sds.modules.model_station.claude_subscription import (
    ARGUMENTS,
    CLI,
    FAILED,
    MOST_OUTPUT_VARIABLE,
    NO_TOKEN,
    NO_USAGE,
    NOT_A_RESULT,
    Ran,
)
from sds.modules.model_station.contract import NO_COST_LEFT, Said
from tests.modules.model_station.conftest import CONVERSATION, MODEL, RESULT, Cli, subscription

AN_ERROR = {"type": "result", "is_error": True, "usage": {"input_tokens": 1, "output_tokens": 1}}


def test_a_send_runs_the_pinned_cli_with_every_tool_off_and_reads_its_result():
    cli = Cli()
    answer = subscription(cli).send(CONVERSATION)

    [(arguments, given, environment, folder)] = cli.runs
    assert arguments[: 1 + len(ARGUMENTS)] == (CLI, *ARGUMENTS)
    assert arguments[4:6] == ("--tools", "")
    assert arguments[-4:] == ("--model", MODEL, "--system-prompt", CONVERSATION.system)
    assert b"Show prices on the menu." in given
    assert environment["HOME"] == str(folder)
    assert (answer.answer, answer.text, answer.cost) == (Said.REPLIED, '{"action": "done"}', 1_500)


def test_the_cli_runs_in_an_empty_folder_that_is_removed_after():
    cli = Cli()
    subscription(cli).send(CONVERSATION)

    [(_, _, _, folder)] = cli.runs
    assert not folder.exists()


@pytest.mark.parametrize(
    ("ran", "reason"),
    [
        (Ran(1, b"zz-cli-words"), FAILED),
        (Ran(0, json.dumps(AN_ERROR).encode()), NOT_A_RESULT),
        (Ran(0, json.dumps({**json.loads(RESULT), "usage": {}}).encode()), NO_USAGE),
        (
            Ran(0, json.dumps({**json.loads(RESULT), "usage": {"output_tokens": 9}}).encode()),
            NO_USAGE,
        ),
    ],
)
def test_a_run_of_any_other_shape_is_couldnt_check_in_fixed_words(ran, reason):
    answer = subscription(Cli(ran)).send(CONVERSATION)

    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, reason)
    # Only a run whose usage can't be read leaves the budget to count the most it allowed.
    assert answer.cost_unread is (reason == NO_USAGE)


def test_with_no_token_the_cli_isnt_run():
    cli = Cli()
    answer = subscription(cli, read=lambda: None).send(CONVERSATION)

    assert cli.runs == []
    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, NO_TOKEN)


def test_a_send_given_the_most_it_may_cost_caps_the_reply_at_what_is_left():
    cli = Cli()
    subscription(cli).send(CONVERSATION, most_cost=1_000)

    # The system text's 16 bytes and the input's 29, each with 64 tokens of framing: 173 tokens.
    [(_, _, environment, _)] = cli.runs
    assert environment[MOST_OUTPUT_VARIABLE] == "827"


def test_a_send_whose_cost_left_pays_for_no_reply_runs_nothing():
    cli = Cli()
    answer = subscription(cli).send(CONVERSATION, most_cost=173)

    assert (answer.answer, answer.reason) == (Said.COULDNT_CHECK, NO_COST_LEFT)
    assert cli.runs == []
