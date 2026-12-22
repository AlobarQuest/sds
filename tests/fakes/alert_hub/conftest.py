"""A fake alert-hub, which stands where the HTTPS sender stands. Nothing here is real."""

import json
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from sds.identity_and_secrets.outbound import Reply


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

    def __call__(self, method, url, headers, body, timeout, largest_body=None) -> Reply:
        self.sent.append(Sent(method, url, dict(headers), body, timeout))
        if self.raises is not None:
            raise self.raises
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def _reply(reply: object) -> Reply:
    if isinstance(reply, Reply):
        return reply
    return Reply(202, json.dumps(reply).encode())
