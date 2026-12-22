"""A fake plain-HTTP connection for the HTTPS redirect reader, so nothing is sent."""

import socket
from collections.abc import Mapping
from dataclasses import dataclass, field

from sds.modules.https_redirect.reader import read_redirect

HOST = "app.example.test"
MARKER = "zz-app-marker"


@dataclass
class FakeReply:
    status: int
    location: str | None

    def getheader(self, name: str) -> str | None:
        return self.location if name == "Location" else None


@dataclass
class FakeConnection:
    """A plain-HTTP connection that answers `reply`, or raises `failure` when asked."""

    reply: FakeReply | None = None
    failure: Exception | None = None
    made: list[tuple[str, int, float]] = field(default_factory=list)
    sent: list[tuple[str, str, Mapping[str, str]]] = field(default_factory=list)
    closed: bool = False
    sock: socket.socket = field(default_factory=socket.socket)

    def __call__(self, host: str, port: int, *, timeout: float) -> "FakeConnection":
        self.made.append((host, port, timeout))
        return self

    def connect(self) -> None:
        pass

    def request(self, method: str, url: str, *, headers: Mapping[str, str]) -> None:
        self.sent.append((method, url, headers))
        if self.failure is not None:
            raise self.failure

    def getresponse(self) -> FakeReply:
        assert self.reply is not None
        return self.reply

    def close(self) -> None:
        self.sock.close()
        self.closed = True


def read(connection: FakeConnection):
    return read_redirect(HOST, timeout=5.0, connect=connection)
