"""The launch asks' made-up work, image, and limits, the asks themselves, and the launch call's
made-up answers and malformed replies. Nothing here is real."""

import json
from datetime import timedelta

import pytest

from sds.identity_and_secrets.landlord_launch import (
    EXPIRY_ALLOWANCE,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from tests.identity_and_secrets.landlord.conftest import MERGED, NOW, RESOURCE_NAME

WORK = "work-made-up-41"
ROUND = 2
NUMBER = 1
# A made-up image, pinned by a made-up digest: 64 lowercase hex characters.
IMAGE = "registry.example.test/sds/toolchain@sha256:" + "ab12" * 16
CPU_MILLICORES = 2_000
MEMORY_MIB = 4_096
TIME_LIMIT_S = 1_800
EXPIRY = NOW + timedelta(seconds=TIME_LIMIT_S)
# The latest expiry the contract allows for a start asked at `NOW`.
LATEST = EXPIRY + EXPIRY_ALLOWANCE
# The stand-in landlord names the first launch it starts this.
LAUNCH = "launch-1"
OTHER_LAUNCH = "launch-9"
# Distinctive, so a test can show it never reaches a reason or a reply's text.
MARKER = "zz-launch-marker-p7"

START = {
    "work": WORK,
    "round": ROUND,
    "number": NUMBER,
    "image": IMAGE,
    "repository": RESOURCE_NAME,
    "commit": MERGED,
    "cpu_millicores": CPU_MILLICORES,
    "memory_mib": MEMORY_MIB,
    "time_limit_s": TIME_LIMIT_S,
}
ASKED = StartAsk(**START)

START_ANSWERS = {
    "started": StartAnswer(Start.STARTED, launch=LAUNCH, expires_at=EXPIRY),
    "ended": StartAnswer(Start.ENDED),
    **{
        f"refused: {refusal.name}": StartAnswer(Start.REFUSED, refusal=refusal)
        for refusal in Refusal
    },
    "couldn't check": StartAnswer(Start.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}
REMOVE_ANSWERS = {
    "removed": RemoveAnswer(Remove.REMOVED, launch=LAUNCH),
    "already gone": RemoveAnswer(Remove.ALREADY_GONE, launch=LAUNCH),
    **{
        f"refused: {refusal.name}": RemoveAnswer(Remove.REFUSED, refusal=refusal)
        for refusal in Refusal
    },
    "couldn't check": RemoveAnswer(Remove.COULDNT_CHECK, reason=f"{MARKER} the landlord's words"),
}


@pytest.fixture
def start(caller):
    """Asks `caller` to start the launch `START` names, with `changed` values in place, at `NOW`."""

    def asked(**changed: object):
        return caller.start_launch(**(START | {"now": NOW} | changed))

    return asked


@pytest.fixture
def remove(caller):
    """Asks `caller` to remove the launch named `launch`."""

    def asked(launch: object = LAUNCH):
        return caller.remove_launch(launch)

    return asked


@pytest.fixture
def started(start):
    """Starts the launch `START` names, so a remove has one to remove."""
    answer = start()
    assert answer.answer is Start.STARTED
    assert answer.launch == LAUNCH
    return answer


@pytest.fixture
def guard_refuses(landlord_outbound):
    """Gives the guard a permit that allows nothing, in place of the one each ask gives it."""
    send = landlord_outbound.send

    def refused(method, host, path, **kwargs):
        return send(method, host, path, **(kwargs | {"permit": lambda *_: False}))

    landlord_outbound.send = refused


def started_body(**changed: object) -> dict[str, object]:
    """The landlord's started reply for `START`, with `changed` keys added or replaced."""
    names = {"work": WORK, "round": ROUND, "number": NUMBER}
    return {"launch": LAUNCH, **names, "expires_at": EXPIRY.isoformat()} | changed


def _start_reply(answer: object, **changed: object) -> str:
    """A start reply's text about the launch asked, with `changed` keys added or replaced."""
    names = {"work": WORK, "round": ROUND, "number": NUMBER}
    return json.dumps(names | {"answer": answer} | changed)


def malformed_start(echo: str) -> dict[str, object]:
    """Start replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    done = Start.STARTED.value
    refused = Start.REFUSED.value
    good = {"launch": LAUNCH, "expires_at": EXPIRY.isoformat()}
    return {
        "no text": None,
        "a number": 7,
        "bytes": _start_reply(done, **good).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _start_reply(done, **good)[:-1] + f', "work": "{echo}"}}',
        "a constant JSON doesn't have": _start_reply(done, **good)[:-1] + ', "round": NaN}',
        "no answer": json.dumps({"work": WORK, "round": ROUND, "number": NUMBER, "status": echo}),
        "an unknown answer": _start_reply(echo),
        "an answer that isn't text": _start_reply([echo]),
        "started with another key": _start_reply(done, **good, detail=echo),
        "started with no launch": _start_reply(done, expires_at=EXPIRY.isoformat()),
        "started with no expiry": _start_reply(done, launch=LAUNCH),
        "started with a launch that isn't a name": _start_reply(
            done, **(good | {"launch": f"{echo} !"})
        ),
        "started with a launch that isn't text": _start_reply(done, **(good | {"launch": [echo]})),
        "started with an expiry that isn't a time": _start_reply(
            done, **(good | {"expires_at": echo})
        ),
        "started with an expiry without a zone": _start_reply(
            done, **(good | {"expires_at": EXPIRY.replace(tzinfo=None).isoformat()})
        ),
        "started, expired by the time it's read": _start_reply(
            done, **(good | {"expires_at": NOW.isoformat()})
        ),
        "started past the limit plus the allowance": _start_reply(
            done, **(good | {"expires_at": (LATEST + timedelta(seconds=1)).isoformat()})
        ),
        "ended with a launch": _start_reply(Start.ENDED.value, launch=LAUNCH),
        "started with a refusal": _start_reply(done, **good, refused="not_on_the_list"),
        "a refusal with none named": _start_reply(refused),
        "an unknown refusal": _start_reply(refused, refused=echo),
        "a refusal that isn't text": _start_reply(refused, refused=[echo]),
        "couldn't check with a reason": _start_reply(Start.COULDNT_CHECK.value, reason=echo),
        "another work": _start_reply(done, **good, work=echo),
        "a work that isn't text": _start_reply(done, **good, work=[echo]),
        "another round": _start_reply(done, **good, round=ROUND + 1),
        "a round that isn't a whole number": _start_reply(done, **good, round=float(ROUND)),
        "a round given as true": _start_reply(Start.ENDED.value, number=True),
        "another number": _start_reply(done, **good, number=NUMBER + 1),
        "a number given as text": _start_reply(done, **good, number=str(NUMBER)),
    }


def _remove_reply(answer: object, **changed: object) -> str:
    """A remove reply's text about the launch asked, with `changed` keys added or replaced."""
    return json.dumps({"launch": LAUNCH, "answer": answer} | changed)


def malformed_remove(echo: str) -> dict[str, object]:
    """Remove replies of shapes the call doesn't write, each holding `echo` where it can."""
    done = Remove.REMOVED.value
    refused = Remove.REFUSED.value
    return {
        "no text": None,
        "a number": 7,
        "bytes": _remove_reply(done).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": _remove_reply(done)[:-1] + f', "launch": "{echo}"}}',
        "a constant JSON doesn't have": _remove_reply(done)[:-1] + ', "answer": NaN}',
        "no answer": json.dumps({"launch": LAUNCH, "status": echo}),
        "no launch": json.dumps({"answer": done}),
        "an unknown answer": _remove_reply(echo),
        "an answer that isn't text": _remove_reply([echo]),
        "removed with another key": _remove_reply(done, detail=echo),
        "already gone with another key": _remove_reply(Remove.ALREADY_GONE.value, detail=echo),
        "removed with a refusal": _remove_reply(done, refused="not_on_the_list"),
        "a refusal with none named": _remove_reply(refused),
        "an unknown refusal": _remove_reply(refused, refused=echo),
        "a refusal that isn't text": _remove_reply(refused, refused=[echo]),
        "couldn't check with a reason": _remove_reply(Remove.COULDNT_CHECK.value, reason=echo),
        "another launch": _remove_reply(done, launch=OTHER_LAUNCH),
        "a launch that isn't a name": _remove_reply(done, launch=f"{echo} !"),
        "a refusal about another launch": _remove_reply(
            refused, launch=echo, refused="not_on_the_list"
        ),
    }
