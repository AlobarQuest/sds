"""A fake alert-hub, a made-up host and token, and made-up alerts. Nothing here is real.

The fake stands where the HTTPS sender stands, under the outbound guard, so every request a test
makes goes through the real guard and the sender's real permit.
"""

import json
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.sender import AlertSender

MADE_UP_TOKEN = "made-up-alert-hub-token-for-tests"
HOST = "alerts.example.test"
TIMEOUT = 5.0
ALERT_ID = "0b6f3c1e-2d4a-4f5b-9c8d-7e6f5a4b3c2d"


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
    def json(self) -> object:
        assert self.body is not None
        return json.loads(self.body)


@dataclass
class FakeAlertHub:
    """Gives out its replies in turn; the last one is given out from then on. An exception in
    `raises` is raised in place of any reply."""

    replies: list[Reply] = field(default_factory=list)
    sent: list[Sent] = field(default_factory=list)
    raises: Exception | None = None

    def answer(self, *replies: object) -> None:
        self.replies = [_reply(reply) for reply in replies]

    def __call__(self, method, url, headers, body, timeout) -> Reply:
        self.sent.append(Sent(method, url, dict(headers), body, timeout))
        if self.raises is not None:
            raise self.raises
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def _reply(reply: object) -> Reply:
    if isinstance(reply, Reply):
        return reply
    return Reply(202, json.dumps(reply).encode())


class Made:
    """Made-up values and alert-hub replies, in the shapes alert-hub's source gives."""

    TOKEN = MADE_UP_TOKEN
    HOST = HOST
    TIMEOUT = TIMEOUT
    ALERT_ID = ALERT_ID
    ALERT = Alert(
        key="sds:example:stuck-work",
        severity="warning",
        status="firing",
        title="Work is past its time limit",
        message="A made-up task waited past its limit at Make.",
    )

    @classmethod
    def alert(cls, **changes):
        return replace(cls.ALERT, **changes)

    @staticmethod
    def accepted(outcome="created", alert_id=ALERT_ID):
        return {"status": "accepted", "id": alert_id, "outcome": outcome}

    @staticmethod
    def invalid(*details):
        return Reply(400, json.dumps({"error": "invalid", "details": list(details)}).encode())


@pytest.fixture
def made():
    return Made


@pytest.fixture
def token():
    return SecretValue(MADE_UP_TOKEN)


@pytest.fixture
def hub():
    fake = FakeAlertHub()
    fake.answer(Made.accepted())
    return fake


@pytest.fixture
def waits():
    return []


@pytest.fixture
def outbound(hub, waits):
    return Outbound(hub, sleep=waits.append)


@pytest.fixture
def sender(token, outbound):
    return AlertSender(HOST, token, outbound, timeout=TIMEOUT)
