"""A landlord served on a real local socket, with fake vendors: no test makes a network call
beyond 127.0.0.1. Every credential and token is made when the tests run, so no file holds one."""

import http.client
import json
import secrets
import socket
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository
from sds.landlord.credentials import hash_of
from sds.landlord.server import Landlord, landlord_server
from sds.landlord.vendors import IssuedToken, VendorFailed

COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
BUILT_FROM = "89abcdef0123456789abcdef0123456789abcdef"
EXPIRES = datetime(2026, 12, 15, 21, 0, tzinfo=UTC)

LIST = """
[clients.client-a.repositories.a-web]
repository = "made-up-owner/a-web"
installation = 101

[clients.client-a.apps]
a-web-app = "appuuida1"

[clients.client-b.repositories.b-web]
repository = "made-up-owner/b-web"
installation = 202

[clients.client-b.apps]
b-web-app = "appuuidb1"
"""


def made_up_credential() -> str:
    return "sdsl_" + secrets.token_urlsafe(32)


def made_up_token() -> str:
    return "ghs_" + secrets.token_urlsafe(27)


@dataclass
class FakeTokens:
    token: str = field(default_factory=made_up_token)
    asked: list[Repository] = field(default_factory=list)
    failing: bool = False

    def token_for(self, repository: Repository) -> IssuedToken:
        self.asked.append(repository)
        if self.failing:
            raise VendorFailed("GitHub gave no token")
        return IssuedToken(SecretValue(self.token), EXPIRES)


@dataclass
class FakeHosting:
    deployed: list[tuple[str, str]] = field(default_factory=list)
    variables: list[tuple[str, str, str]] = field(default_factory=list)
    failing: bool = False

    def deploy(self, app: str, commit: str) -> None:
        self.deployed.append((app, commit))
        if self.failing:
            raise VendorFailed("Coolify didn't start the deploy")

    def set_variable(self, app: str, name: str, value: str) -> None:
        self.variables.append((app, name, value))
        if self.failing:
            raise VendorFailed("Coolify didn't set the variable")


@dataclass
class Running:
    port: int
    credentials: dict[str, str]
    tokens: FakeTokens
    hosting: FakeHosting
    paths: dict[str, object]

    def ask(self, path, body, *, client="client-a", credential=None, method="POST", headers=None):
        """The status and the body of one ask, with `client`'s credential unless another is
        given. A body that isn't bytes is sent as JSON."""
        sent = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        given = {"Content-Type": "application/json"}
        token = credential if credential is not None else self.credentials.get(client)
        if token:
            given["Authorization"] = f"Bearer {token}"
        given |= headers or {}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=sent, headers=given)
            reply = connection.getresponse()
            return reply.status, reply.read()
        finally:
            connection.close()

    def raw(self, request: bytes) -> bytes:
        """The whole reply to `request`, sent as it is."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as sent:
            sent.sendall(request)
            sent.shutdown(socket.SHUT_WR)
            reply = b""
            while chunk := sent.recv(65536):
                reply += chunk
            return reply


def write_hashes(path, credentials):
    path.write_text(json.dumps({client: hash_of(value) for client, value in credentials.items()}))


@contextmanager
def running_landlord(tmp_path, tokens, hosting):
    """A landlord served on 127.0.0.1 with `tokens` and `hosting`, its list, and a credential for
    each of two clients."""
    credentials = {"client-a": made_up_credential(), "client-b": made_up_credential()}
    clients, hashes = tmp_path / "clients.toml", tmp_path / "hashes.json"
    clients.write_text(LIST)
    write_hashes(hashes, credentials)
    served = Landlord(clients=clients, hashes=hashes, tokens=tokens, hosting=hosting)
    server = landlord_server(("127.0.0.1", 0), served, built_from=BUILT_FROM)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        paths = {"clients": clients, "hashes": hashes}
        yield Running(server.server_address[1], credentials, tokens, hosting, paths)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


@pytest.fixture
def landlord(tmp_path):
    with running_landlord(tmp_path, FakeTokens(), FakeHosting()) as running:
        yield running


def log_lines(captured) -> list[dict]:
    """Each line the landlord wrote to stdout, read as JSON: a line that isn't fails the test."""
    return [json.loads(line) for line in captured.out.splitlines() if line.strip()]


@dataclass(frozen=True)
class Sent:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes


class FakeSender:
    """The sender under the outbound guard: it records each request and gives the next reply, or
    raises it when it's an exception."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent: list[Sent] = []

    def __call__(self, method, url, headers, body, timeout):
        self.sent.append(Sent(method, url, dict(headers), body or b""))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def outbound(sender):
    return Outbound(sender, sleep=lambda _: None)


def json_reply(status, body):
    return Reply(status, json.dumps(body).encode())


@dataclass
class Placed:
    """A placed value's source that gives `value`, or not there when it's None."""

    value: str | None

    def read(self):
        if self.value is None:
            return CredentialAnswer(Read.NOT_THERE)
        return CredentialAnswer(Read.THE_VALUE, SecretValue(self.value))


def made_up_app_key():
    """An RSA key made when the tests run: its private PEM, as placed, and its public key."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return pem.decode().strip(), key.public_key()


@pytest.fixture(scope="session")
def app_key():
    return made_up_app_key()
