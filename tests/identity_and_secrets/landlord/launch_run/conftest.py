"""The run and close asks' made-up launch, step, command, and output, the asks themselves, and the
run call's made-up answers and malformed replies. Nothing here is real."""

import json

import pytest

from sds.identity_and_secrets.landlord_launch import Start
from sds.identity_and_secrets.landlord_launch_run import (
    Close,
    CloseAnswer,
    Network,
    Run,
    RunAnswer,
    RunAsk,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from tests.identity_and_secrets.landlord.conftest import NOW
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, MARKER, START

STEP = 1
COMMAND = ["make", "test"]
RUN_TIME_LIMIT_S = 600
# What the stand-in landlord says the made-up command wrote.
OUTPUT = "ran make test"

RUN = {"launch": LAUNCH, "step": STEP, "command": COMMAND, "time_limit_s": RUN_TIME_LIMIT_S}
RUN_ASKED = RunAsk(**RUN)

FINISHED = RunAnswer(
    Run.FINISHED,
    exit_code=0,
    timed_out=False,
    output=OUTPUT,
    output_cut=False,
    network=Network.OPEN,
)
RUN_ANSWERS = {
    "finished": FINISHED,
    "finished, failing": RunAnswer(
        Run.FINISHED,
        exit_code=255,
        timed_out=False,
        output="",
        output_cut=True,
        network=Network.CLOSED,
    ),
    "finished, timed out": RunAnswer(
        Run.FINISHED,
        exit_code=None,
        timed_out=True,
        output=OUTPUT,
        output_cut=False,
        network=Network.CLOSED,
    ),
    "running": RunAnswer(Run.RUNNING),
    "gone": RunAnswer(Run.GONE),
    **{f"refused: {refusal.name}": RunAnswer(Run.REFUSED, refusal=refusal) for refusal in Refusal},
    "couldn't check": RunAnswer(Run.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}
CLOSE_ANSWERS = {
    "closed": CloseAnswer(Close.CLOSED),
    "gone": CloseAnswer(Close.GONE),
    **{
        f"refused: {refusal.name}": CloseAnswer(Close.REFUSED, refusal=refusal)
        for refusal in Refusal
    },
    "couldn't check": CloseAnswer(Close.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}


@pytest.fixture
def launched(caller):
    """Starts the launch `START` names, so a run or a close has one to act in."""
    answer = caller.start_launch(**(START | {"now": NOW}))
    assert answer.answer is Start.STARTED
    assert answer.launch == LAUNCH
    return answer


@pytest.fixture
def run(caller):
    """Asks `caller` to run the command `RUN` names, with `changed` values in place."""

    def asked(**changed: object):
        return caller.run_in_launch(**(RUN | changed))

    return asked


@pytest.fixture
def close(caller):
    """Asks `caller` to close the network of the launch named `launch`."""

    def asked(launch: object = LAUNCH):
        return caller.close_network(launch)

    return asked


def finished_body(**changed: object) -> dict[str, object]:
    """The landlord's finished reply for `RUN`, with `changed` keys added or replaced."""
    return {
        "launch": LAUNCH,
        "step": STEP,
        "command": COMMAND,
        "exit_code": 0,
        "output": OUTPUT,
        "output_cut": False,
        "network": "open",
    } | changed


def _run_reply(answer: object, **changed: object) -> str:
    """A run reply's text about the run asked, with `changed` keys added or replaced."""
    return json.dumps(
        {"launch": LAUNCH, "step": STEP, "command": COMMAND, "answer": answer} | changed
    )


def malformed_run(echo: str) -> dict[str, object]:
    """Run replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    done = Run.FINISHED.value
    refused = Run.REFUSED.value
    good = {"exit_code": 0, "output": OUTPUT, "output_cut": False, "network": "open"}
    return {
        "no text": None,
        "a number": 7,
        "bytes": _run_reply(done, **good).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _run_reply(done, **good)[:-1] + f', "launch": "{echo}"}}',
        "a constant JSON doesn't have": _run_reply(done, **good)[:-1] + ', "step": NaN}',
        "no answer": json.dumps({"launch": LAUNCH, "step": STEP, "command": COMMAND, "x": echo}),
        "an unknown answer": _run_reply(echo),
        "an answer that isn't text": _run_reply([echo]),
        "finished with another key": _run_reply(done, **good, detail=echo),
        **{
            f"finished without {key}": _run_reply(
                done, **{k: v for k, v in good.items() if k != key}
            )
            for key in good
        },
        "finished with an exit code of 256": _run_reply(done, **(good | {"exit_code": 256})),
        "finished with an exit code of -1": _run_reply(done, **(good | {"exit_code": -1})),
        "finished with an exit code of true": _run_reply(done, **(good | {"exit_code": True})),
        "finished with an exit code of 1.0": _run_reply(done, **(good | {"exit_code": 1.0})),
        "finished with an exit code given as text": _run_reply(
            done, **(good | {"exit_code": echo})
        ),
        "finished with output that isn't text": _run_reply(done, **(good | {"output": [echo]})),
        "finished with output past the most": _run_reply(done, **(good | {"output": "x" * 65_537})),
        "finished with a cut that isn't a bool": _run_reply(done, **(good | {"output_cut": echo})),
        "finished with another network": _run_reply(done, **(good | {"network": echo})),
        "running with an exit code": _run_reply(Run.RUNNING.value, exit_code=0),
        "gone with output": _run_reply(Run.GONE.value, output=echo),
        "finished with a refusal": _run_reply(done, **good, refused="not_on_the_list"),
        "a refusal with none named": _run_reply(refused),
        "an unknown refusal": _run_reply(refused, refused=echo),
        "a refusal that isn't text": _run_reply(refused, refused=[echo]),
        "couldn't check with a reason": _run_reply(Run.COULDNT_CHECK.value, reason=echo),
        "another launch": _run_reply(done, **good, launch="launch-9"),
        "a launch that isn't a name": _run_reply(done, **good, launch=f"{echo} !"),
        "another step": _run_reply(done, **good, step=STEP + 1),
        "a step given as true": _run_reply(Run.RUNNING.value, step=True),
        "a step given as 1.0": _run_reply(Run.RUNNING.value, step=1.0),
        "another command": _run_reply(done, **good, command=[echo]),
        "a command given as text": _run_reply(done, **good, command=" ".join(COMMAND)),
    }


def _close_reply(answer: object, **changed: object) -> str:
    """A close reply's text about the launch asked, with `changed` keys added or replaced."""
    return json.dumps({"launch": LAUNCH, "answer": answer} | changed)


def malformed_close(echo: str) -> dict[str, object]:
    """Close replies of shapes the call doesn't write, each holding `echo` where it can."""
    done = Close.CLOSED.value
    refused = Close.REFUSED.value
    return {
        "no text": None,
        "a number": 7,
        "bytes": _close_reply(done).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _close_reply(done)[:-1] + f', "launch": "{echo}"}}',
        "a constant JSON doesn't have": _close_reply(done)[:-1] + ', "answer": NaN}',
        "no answer": json.dumps({"launch": LAUNCH, "status": echo}),
        "no launch": json.dumps({"answer": done}),
        "an unknown answer": _close_reply(echo),
        "an answer that isn't text": _close_reply([echo]),
        "closed with another key": _close_reply(done, detail=echo),
        "gone with another key": _close_reply(Close.GONE.value, detail=echo),
        "closed with a refusal": _close_reply(done, refused="not_on_the_list"),
        "a refusal with none named": _close_reply(refused),
        "an unknown refusal": _close_reply(refused, refused=echo),
        "a refusal that isn't text": _close_reply(refused, refused=[echo]),
        "couldn't check with a reason": _close_reply(Close.COULDNT_CHECK.value, reason=echo),
        "another launch": _close_reply(done, launch="launch-9"),
        "a launch that isn't a name": _close_reply(done, launch=f"{echo} !"),
    }
