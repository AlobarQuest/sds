"""A fake member's app, a made-up host and path. Nothing here is real.

The fake app is the running-commit tests' own, standing where the HTTPS sender stands, under the
outbound guard, so every request a test makes goes through the real guard and the reader's real
permit.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.health.reader import HealthReader
from tests.modules.running_commit.conftest import FakeApp

HOST = "app.example.test"
PATH = "/api/health"
TIMEOUT = 5.0
# Distinctive, so a test can show it never reaches a reason.
MARKER = "zz-health-marker-q7"
# A body that would fail any parse: not UTF-8, not JSON, and holding the marker.
UNPARSEABLE = b"\xff\xfe{" + MARKER.encode() + b"[[["


@pytest.fixture
def app():
    fake = FakeApp()
    fake.answer(Reply(200, UNPARSEABLE))
    return fake


@pytest.fixture
def waits():
    return []


@pytest.fixture
def outbound(app, waits):
    return Outbound(app, sleep=waits.append)


@pytest.fixture
def reader(outbound):
    return HealthReader(HOST, PATH, outbound, timeout=TIMEOUT)


def call_reply(answer: object, **changed: object) -> str:
    """A call's reply text about the host and path asked, with `changed` keys added or replaced."""
    return json.dumps({"host": HOST, "path": PATH, "answer": answer} | changed)


def malformed_replies(echo: str) -> dict[str, object]:
    """Call replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    passed = "passed"
    return {
        "no text": None,
        "a number": 7,
        "bytes": call_reply(passed).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": call_reply(passed)[:-1] + f', "host": "{echo}"}}',
        "a constant JSON doesn't have": call_reply(passed)[:-1] + ', "x": NaN}',
        "no answer": json.dumps({"host": HOST, "path": PATH, "status": echo}),
        "an unknown answer": call_reply(echo),
        "an answer that isn't text": call_reply([echo]),
        "an answer as an object": call_reply({"answer": echo}),
        "an answer in another case": call_reply("PASSED"),
        "passed with a reason": call_reply(passed, reason=echo),
        "failed with a status": call_reply("failed", status=echo),
        "couldn't check with a reason": call_reply("couldn't check", reason=echo),
        "no host": json.dumps({"path": PATH, "answer": passed}),
        "another host": call_reply(passed, host=f"{echo}.example.test"),
        "another path": call_reply(passed, path=f"/{echo}"),
        "a host that isn't text": call_reply(passed, host=[echo]),
    }
