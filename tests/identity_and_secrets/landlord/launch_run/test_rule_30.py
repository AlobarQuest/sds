"""Rule 30, the run and close asks' part: the landlord's reply is checked whole before it's used.

Finished is exactly the contract's seven keys: the launch, step, and command each equal to what was
asked, of the same kind, so a reply whose command differs is couldn't check, since the landlord ran
something else under that step; the exit code a whole number from 0 to 255, or null when the command
timed out; the output text of at most the contract's bytes; whether it was cut a bool; and the
network open or closed. Running is exactly the launch and step asked, and gone exactly the launch
asked. Closed and gone, for a close, are exactly the launch asked. A refusal is exactly the
landlord's one. Anything else couldn't check, and no part of it is used. The run call's replies are
read whole, about the run asked, before any of it is used.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import ENDED_STATUS
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSED_STATUS,
    FINISHED_STATUS,
    MOST_OUTPUT_BYTES,
    RUNNING_STATUS,
    Close,
    Run,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal
from sds.identity_and_secrets.launch_run_call import read_close_reply, read_run_reply
from tests.identity_and_secrets.landlord.conftest import reply
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, MARKER, OTHER_LAUNCH
from tests.identity_and_secrets.landlord.launch_run.conftest import (
    COMMAND,
    RUN_ASKED,
    STEP,
    finished_body,
    malformed_close,
    malformed_run,
)

NOT_JSON_OBJECTS = [b"", b"not json", b"[]", b'"text"', b"null", b"{", b"[" * 100_000]
NOTHING_USED = (None, None, None, None, None, None)


def _run_couldnt(run, landlord, body: object, status: int = FINISHED_STATUS) -> None:
    landlord.answer(reply(status, body))
    answer = run()
    assert answer.answer is Run.COULDNT_CHECK
    used = (
        answer.exit_code,
        answer.timed_out,
        answer.output,
        answer.output_cut,
        answer.network,
        answer.refusal,
    )
    assert used == NOTHING_USED


def _close_couldnt(close, landlord, body: object, status: int = CLOSED_STATUS) -> None:
    landlord.answer(reply(status, body))
    answer = close()
    assert answer.answer is Close.COULDNT_CHECK
    assert answer.refusal is None


@pytest.mark.parametrize("status", [FINISHED_STATUS, RUNNING_STATUS, ENDED_STATUS])
@pytest.mark.parametrize("body", [*NOT_JSON_OBJECTS, b'{"step": NaN}'])
def test_rule_30_a_run_body_that_isnt_a_json_object_couldnt_check(run, landlord, body, status):
    _run_couldnt(run, landlord, body, status)


def test_rule_30_a_finished_reply_with_an_extra_key_couldnt_check(run, landlord):
    _run_couldnt(run, landlord, finished_body(detail="x"))


@pytest.mark.parametrize("missing", list(finished_body()))
def test_rule_30_a_finished_reply_missing_a_key_couldnt_check(run, landlord, missing):
    body = finished_body()
    del body[missing]
    _run_couldnt(run, landlord, body)


def test_rule_30_a_finished_reply_naming_a_key_twice_couldnt_check(run, landlord):
    text = reply(FINISHED_STATUS, finished_body()).body[:-1] + f', "launch": "{LAUNCH}"}}'.encode()
    _run_couldnt(run, landlord, text)


@pytest.mark.parametrize(
    "changed",
    [
        {"launch": OTHER_LAUNCH},
        {"launch": [LAUNCH]},
        {"step": STEP + 1},
        {"step": True},
        {"step": float(STEP)},
        {"step": str(STEP)},
        {"step": None},
    ],
)
def test_rule_30_a_finished_reply_about_another_launch_or_step_couldnt_check(
    run, landlord, changed
):
    _run_couldnt(run, landlord, finished_body(**changed))


@pytest.mark.parametrize(
    "command",
    [
        ["make", "other"],
        [*COMMAND, "--more"],
        COMMAND[:1],
        " ".join(COMMAND),
        [],
        None,
        [COMMAND],
    ],
)
def test_rule_30_a_finished_reply_whose_command_differs_couldnt_check(run, landlord, command):
    _run_couldnt(run, landlord, finished_body(command=command))


def test_rule_30_a_finished_reply_whose_command_differs_says_another_command_ran(run, landlord):
    landlord.answer(reply(FINISHED_STATUS, finished_body(command=["make", "other"])))
    assert "another command" in run().reason


@pytest.mark.parametrize("exit_code", [256, -1, True, False, 1.0, "0", [0]], ids=repr)
def test_rule_30_an_exit_code_outside_the_contract_couldnt_check(run, landlord, exit_code):
    _run_couldnt(run, landlord, finished_body(exit_code=exit_code))


@pytest.mark.parametrize(
    "output",
    ["x" * (MOST_OUTPUT_BYTES + 1), "é" * (MOST_OUTPUT_BYTES // 2 + 1), None, 7, ["x"]],
    ids=["65,537 bytes", "past the most in two-byte characters", "null", "a number", "a list"],
)
def test_rule_30_an_output_outside_the_contract_couldnt_check(run, landlord, output):
    _run_couldnt(run, landlord, finished_body(output=output))


def test_rule_30_an_output_that_isnt_utf_8_couldnt_check(run, landlord):
    text = reply(FINISHED_STATUS, finished_body(output="PLACE")).body.replace(b"PLACE", b"\\ud800")
    _run_couldnt(run, landlord, text)


def test_rule_30_an_output_of_the_most_bytes_is_used(run, landlord):
    output = "x" * MOST_OUTPUT_BYTES
    landlord.answer(reply(FINISHED_STATUS, finished_body(output=output, output_cut=True)))
    assert run().output == output


@pytest.mark.parametrize("cut", [None, 0, 1, "true", "false"])
def test_rule_30_a_cut_that_isnt_a_bool_couldnt_check(run, landlord, cut):
    _run_couldnt(run, landlord, finished_body(output_cut=cut))


@pytest.mark.parametrize("network", ["Open", "CLOSED", "none", "", None, True, ["open"]])
def test_rule_30_a_network_of_another_value_couldnt_check(run, landlord, network):
    _run_couldnt(run, landlord, finished_body(network=network))


@pytest.mark.parametrize(
    "body",
    [
        {"launch": LAUNCH},
        {"step": STEP},
        {"launch": LAUNCH, "step": STEP + 1},
        {"launch": OTHER_LAUNCH, "step": STEP},
        {"launch": LAUNCH, "step": True},
        {"launch": LAUNCH, "step": STEP, "command": COMMAND},
        finished_body(),
        {},
    ],
)
def test_rule_30_a_running_reply_not_exactly_the_run_asked_couldnt_check(run, landlord, body):
    _run_couldnt(run, landlord, body, RUNNING_STATUS)


@pytest.mark.parametrize(
    "body",
    [
        {"launch": OTHER_LAUNCH},
        {"launch": LAUNCH, "step": STEP},
        {"launch": [LAUNCH]},
        {},
    ],
)
def test_rule_30_a_gone_reply_not_exactly_the_launch_asked_couldnt_check(
    run, close, landlord, body
):
    _run_couldnt(run, landlord, body, ENDED_STATUS)
    _close_couldnt(close, landlord, body, ENDED_STATUS)


@pytest.mark.parametrize(
    "body",
    [
        {REFUSED_KEY: Refusal.NOT_A_NAME.value},
        {REFUSED_KEY: "not_allowed"},
        {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value, "detail": "x"},
        {},
        b"forbidden",
    ],
)
def test_rule_30_a_403_that_isnt_the_one_refusal_couldnt_check(run, close, landlord, body):
    _run_couldnt(run, landlord, body, REFUSED_STATUS)
    _close_couldnt(close, landlord, body, REFUSED_STATUS)


@pytest.mark.parametrize("status", [CLOSED_STATUS, ENDED_STATUS])
@pytest.mark.parametrize(
    "body",
    [
        *NOT_JSON_OBJECTS,
        b'{"launch": NaN}',
        f'{{"launch": "{LAUNCH}", "launch": "{LAUNCH}"}}'.encode(),
        {"launch": OTHER_LAUNCH},
        {"launch": LAUNCH.upper()},
        {"launch": LAUNCH, "detail": "x"},
    ],
)
def test_rule_30_a_close_reply_not_exactly_the_launch_asked_couldnt_check(
    close, landlord, status, body
):
    _close_couldnt(close, landlord, body, status)


MALFORMED_RUN = malformed_run(MARKER)
MALFORMED_CLOSE = malformed_close(MARKER)


@pytest.mark.parametrize("text", MALFORMED_RUN.values(), ids=MALFORMED_RUN.keys())
def test_rule_30_a_run_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_run_reply(text, RUN_ASKED)
    assert answer.answer is Run.COULDNT_CHECK
    assert (answer.exit_code, answer.output, answer.network, answer.refusal) == (None,) * 4


@pytest.mark.parametrize("text", MALFORMED_CLOSE.values(), ids=MALFORMED_CLOSE.keys())
def test_rule_30_a_close_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_close_reply(text, LAUNCH)
    assert answer.answer is Close.COULDNT_CHECK
    assert answer.refusal is None
