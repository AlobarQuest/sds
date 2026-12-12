"""The landlord's run and close asks as calls: what Make asks the secret store module, and what it
replies.

A command is run in a launch, or a launch's network closed, in a module call to
`landlord_replies.MODULE`, whose landlord caller makes the ask. A call's ask and a reply's data are
text, so each is a JSON object. A run's ask holds the four values the landlord's contract sends
(`landlord_launch_run`), and nothing else; a close's holds the launch's name. A run's reply holds
the launch and step asked, which name one run, the answer by its value, for finished the exit code
(`null` when the command timed out), the output, whether it was cut, and the network by its value,
and for refused the refusal's value as `refused`. A close's reply holds the launch's name, the
answer by its value, and for refused the refusal's value. The same answer gives the same text. A
run's reply never echoes the command, so a command the caller refused because an argument held the
landlord credential never reaches a reply (rule 23); the caller checks that the landlord ran the
command asked (rule 30). A finished run's reply holds the command's output, so the record's secret
screen applies to it when a call is recorded.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_run_reply` and `read_close_reply` are strict (rule 30) and never raise on the reply: text of
any other shape, an unknown answer, network, or refusal, and a run or launch other than the one
asked give couldn't check, in fixed words that never repeat the reply (rule 23). A couldn't check
reply gives `COULDNT_RUN` or `COULDNT_CLOSE`, so the caller has one path for every couldn't check.
"""

from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_launch import LAUNCH_KEY, TIME_LIMIT_KEY
from sds.identity_and_secrets.landlord_launch_run import (
    COMMAND_KEY,
    EXIT_CODE_KEY,
    NETWORK_KEY,
    OUTPUT_CUT_KEY,
    OUTPUT_KEY,
    RUN_KEYS,
    STEP_KEY,
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
    RunAsk,
    checked_command,
    couldnt_close,
    couldnt_run,
    finished_from,
    is_the_run,
    launch_body,
)
from sds.identity_and_secrets.landlord_replies import ANSWER, REFUSED_KEY, is_a_name, refusal_named
from sds.identity_and_secrets.named import named

RUN_REPLY_KEYS: Final = frozenset({LAUNCH_KEY, STEP_KEY, ANSWER})
FINISHED_GIVES: Final = frozenset({EXIT_CODE_KEY, OUTPUT_KEY, OUTPUT_CUT_KEY, NETWORK_KEY})
CLOSE_REPLY_KEYS: Final = frozenset({LAUNCH_KEY, ANSWER})

COULDNT_RUN: Final = "the secret store module couldn't check the command's run"
COULDNT_CLOSE: Final = "the secret store module couldn't check the launch's network close"
NOT_AN_OBJECT: Final = "the run's or close's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the run's or close's reply doesn't hold the ask's answer"
NOT_ITS_KEYS: Final = "the run's or close's reply's keys aren't the ask's for its answer"
NOT_ASKED: Final = "the run's or close's reply is about a run or launch that wasn't asked"
NOT_A_RUN: Final = (
    "the run's reply's exit code, output, cut, or network isn't of the contract's shape"
)
NOT_A_REFUSAL: Final = "the run's or close's reply's refusal isn't one the landlord gives"
REASONS: Final = frozenset(
    {
        COULDNT_RUN,
        COULDNT_CLOSE,
        NOT_AN_OBJECT,
        NOT_AN_ANSWER,
        NOT_ITS_KEYS,
        NOT_ASKED,
        NOT_A_RUN,
        NOT_A_REFUSAL,
    }
)


def run_ask(asked: RunAsk) -> str:
    """The ask to run the command `asked` names. A launch's name of another shape is refused with
    `ValueError`."""
    if type(asked) is not RunAsk:
        raise ValueError("a run's ask is made from a `RunAsk`")
    _launch_named(asked.launch)
    return compact_text(asked.body())


def run_asked(text: str) -> RunAsk:
    """The run an ask names, for the module that's asked. Anything but the shape `run_ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != RUN_KEYS:
        raise ValueError("the ask isn't one JSON object holding a run's four values")
    return RunAsk(
        launch=_launch_named(body[LAUNCH_KEY]),
        step=_whole(body[STEP_KEY]),
        command=checked_command(body[COMMAND_KEY]),
        time_limit_s=_whole(body[TIME_LIMIT_KEY]),
    )


def run_reply(asked: RunAsk, answer: RunAnswer) -> str:
    """The reply's text for the run `asked` names. Anything but a run's answer is refused with
    `ValueError`."""
    if type(asked) is not RunAsk:
        raise ValueError("a run's reply is about a `RunAsk`")
    if type(answer) is not RunAnswer:
        raise ValueError("a run's reply holds a run's answer")
    written = _run_names(asked) | {ANSWER: answer.answer.value}
    if answer.network is not None:
        written |= {
            EXIT_CODE_KEY: answer.exit_code,
            OUTPUT_KEY: answer.output,
            OUTPUT_CUT_KEY: answer.output_cut,
            NETWORK_KEY: answer.network.value,
        }
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_run_reply(text: object, asked: RunAsk) -> RunAnswer:
    """The run's answer in a reply's text, which is expected to be about the run `asked` names.
    Anything but a `RunAsk` is the caller's mistake, refused with `ValueError`."""
    if type(asked) is not RunAsk:
        raise ValueError("a run's reply is read about a `RunAsk`")
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_run(NOT_AN_OBJECT)
    answer = named(Run, body.get(ANSWER))
    if answer is None:
        return couldnt_run(NOT_AN_ANSWER)
    given = {Run.FINISHED: FINISHED_GIVES, Run.REFUSED: {REFUSED_KEY}}
    if set(body) != RUN_REPLY_KEYS | given.get(answer, set()):
        return couldnt_run(NOT_ITS_KEYS)
    if not is_the_run(body, asked):
        return couldnt_run(NOT_ASKED)
    if answer is Run.FINISHED:
        finished = finished_from(
            body[EXIT_CODE_KEY], body[OUTPUT_KEY], body[OUTPUT_CUT_KEY], body[NETWORK_KEY]
        )
        return couldnt_run(NOT_A_RUN) if finished is None else finished
    if answer in (Run.RUNNING, Run.GONE):
        return RunAnswer(answer)
    if answer is Run.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_run(NOT_A_REFUSAL)
        return RunAnswer(Run.REFUSED, refusal=refusal)
    return couldnt_run(COULDNT_RUN)


def close_ask(launch: str) -> str:
    """The ask to close the network of the launch the landlord names `launch`. A name of another
    shape is refused with `ValueError`."""
    return compact_text(launch_body(_launch_named(launch)))


def close_asked(text: str) -> str:
    """The launch an ask names, for the module that's asked. Anything but the shape `close_ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != {LAUNCH_KEY}:
        raise ValueError("the ask isn't one JSON object holding a launch's name")
    return _launch_named(body[LAUNCH_KEY])


def close_reply(launch: str, answer: CloseAnswer) -> str:
    """The reply's text for the close of `launch`. Anything but a close's answer is refused with
    `ValueError`."""
    written: dict[str, str] = launch_body(_launch_named(launch))
    if type(answer) is not CloseAnswer:
        raise ValueError("a close's reply holds a close's answer")
    written[ANSWER] = answer.answer.value
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_close_reply(text: object, launch: str) -> CloseAnswer:
    """The close's answer in a reply's text, which is expected to be about `launch`. A name that
    isn't one is the caller's mistake, refused with `ValueError`."""
    asking = launch_body(_launch_named(launch))
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_close(NOT_AN_OBJECT)
    answer = named(Close, body.get(ANSWER))
    if answer is None:
        return couldnt_close(NOT_AN_ANSWER)
    if set(body) != (CLOSE_REPLY_KEYS | ({REFUSED_KEY} if answer is Close.REFUSED else set())):
        return couldnt_close(NOT_ITS_KEYS)
    if body[LAUNCH_KEY] != asking[LAUNCH_KEY]:
        return couldnt_close(NOT_ASKED)
    if answer in (Close.CLOSED, Close.GONE):
        return CloseAnswer(answer)
    if answer is Close.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_close(NOT_A_REFUSAL)
        return CloseAnswer(Close.REFUSED, refusal=refusal)
    return couldnt_close(COULDNT_CLOSE)


def _run_names(asked: RunAsk) -> dict[str, object]:
    return {LAUNCH_KEY: asked.launch, STEP_KEY: asked.step}


def _launch_named(launch: object) -> str:
    if not isinstance(launch, str) or not is_a_name(launch):
        raise ValueError("a run or a close names the landlord's name for a launch")
    return launch


def _whole(value: object) -> int:
    if type(value) is not int:
        raise ValueError("a run's step and time limit are whole numbers")
    return value
