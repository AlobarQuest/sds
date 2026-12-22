"""A fake member's app, a made-up host, path, and commit. Nothing here is real.

The fake stands where the HTTPS sender stands, under the outbound guard, so every request a test
makes goes through the real guard and the reader's real permit.
"""

import json
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.running_commit.reader import RunningCommitReader
from sds.modules.running_commit.replies import COMMIT_FIELD

HOST = "app.example.test"
PATH = "/api/health"
TIMEOUT = 5.0
COMMIT = "0b435fe" + "1" * 33


@dataclass(frozen=True)
class Sent:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None
    timeout: float

    @property
    def host(self) -> str:
        return urlsplit(self.url).netloc

    @property
    def path(self) -> str:
        return urlsplit(self.url).path

    @property
    def query(self) -> str:
        return urlsplit(self.url).query


@dataclass
class FakeApp:
    """Gives out its replies in turn; the last one is given out from then on. An exception in
    `raises` is raised in place of any reply."""

    replies: list[Reply] = field(default_factory=list)
    sent: list[Sent] = field(default_factory=list)
    raises: Exception | None = None

    def answer(self, *replies: Reply) -> None:
        self.replies = list(replies)

    def __call__(self, method, url, headers, body, timeout, largest_body=None) -> Reply:
        self.sent.append(Sent(method, url, dict(headers), body, timeout))
        if self.raises is not None:
            raise self.raises
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def reply_with(body: object, status: int = 200) -> Reply:
    return Reply(status, json.dumps(body).encode())


def running(commit: object = COMMIT, /, **others: object) -> dict[str, object]:
    """The body an app gives with `commit` in the field the model names, and `others`."""
    return {COMMIT_FIELD: commit, **others}


@pytest.fixture
def app():
    fake = FakeApp()
    fake.answer(reply_with(running()))
    return fake


@pytest.fixture
def waits():
    return []


@pytest.fixture
def outbound(app, waits):
    return Outbound(app, sleep=waits.append)


@pytest.fixture
def reader(outbound):
    return RunningCommitReader(HOST, PATH, outbound, timeout=TIMEOUT)


# Distinctive, so a test can show it never reaches a reason.
MARKER = "zz-running-commit-marker-q4"
OTHER_COMMIT = "0" * 40


def call_reply(answer: object, **changed: object) -> str:
    """A call's reply text about the host and path asked, with `changed` keys added or replaced."""
    return json.dumps({"host": HOST, "path": PATH, "answer": answer} | changed)


def malformed_replies(echo: str) -> dict[str, object]:
    """Call replies of shapes the call doesn't write, each holding `echo` where it can, by case."""
    reported = "reported"
    return {
        "no text": None,
        "a number": 7,
        "bytes": call_reply(reported, commit=COMMIT).encode(),
        "empty": "",
        "not JSON": f"not json {echo}",
        "an array": json.dumps([echo]),
        "a key given twice": call_reply(reported, commit=COMMIT)[:-1] + f', "host": "{echo}"}}',
        "a constant JSON doesn't have": call_reply(reported, commit=COMMIT)[:-1] + ', "x": NaN}',
        "no answer": json.dumps({"host": HOST, "path": PATH, "status": echo}),
        "an unknown answer": call_reply(echo),
        "an answer that isn't text": call_reply([echo]),
        "reported without a commit": call_reply(reported),
        "reported with another key": call_reply(reported, commit=COMMIT, detail=echo),
        "couldn't check with a commit": call_reply("couldn't check", commit=COMMIT),
        "couldn't check with a reason": call_reply("couldn't check", reason=echo),
        "another host": call_reply(reported, commit=COMMIT, host=f"{echo}.example.test"),
        "another path": call_reply(reported, commit=COMMIT, path=f"/{echo}"),
        "a host that isn't text": call_reply(reported, commit=COMMIT, host=[echo]),
        "an upper-case commit": call_reply(reported, commit=COMMIT.upper()),
        "a short commit": call_reply(reported, commit=COMMIT[:7]),
        "a commit that isn't one": call_reply(reported, commit=echo),
        "a commit that isn't text": call_reply(reported, commit=[echo]),
    }
