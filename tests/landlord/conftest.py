"""A landlord served on a real local socket, with fake vendors: no test makes a network call
beyond 127.0.0.1. Every credential and token is made when the tests run, so no file holds one."""

import http.client
import http.server
import io
import json
import os
import secrets
import shutil
import socket
import socketserver
import tarfile
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.placed_file import CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository
from sds.landlord.credentials import hash_of
from sds.landlord.journal import Journal
from sds.landlord.launch_network import REFUSED
from sds.landlord.launches import Launches, LaunchSettings
from sds.landlord.server import Landlord, landlord_server
from sds.landlord.vendors import (
    Container,
    Executed,
    IssuedToken,
    NewContainer,
    PathKind,
    TreeEntry,
    VendorFailed,
)
from sds.modules.github.branch_writer import blob_id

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

[clients.client-a.share]
cpu_millicores = 4000
memory_mib = 8192

[clients.client-b.repositories.b-web]
repository = "made-up-owner/b-web"
installation = 202

[clients.client-b.apps]
b-web-app = "appuuidb1"

[clients.client-b.share]
cpu_millicores = 4000
memory_mib = 8192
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
    launches: Launches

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
def running_landlord(tmp_path, tokens, hosting, launches=None):
    """A landlord served on 127.0.0.1 with `tokens`, `hosting`, and `launches` (a fake Docker and
    a fake member's code unless given), its list, and a credential for each of two clients."""
    credentials = {"client-a": made_up_credential(), "client-b": made_up_credential()}
    clients, hashes = tmp_path / "clients.toml", tmp_path / "hashes.json"
    clients.write_text(LIST)
    write_hashes(hashes, credentials)
    launches = launches or fake_launches(tmp_path)
    served = Landlord(
        clients=clients, hashes=hashes, tokens=tokens, hosting=hosting, launches=launches
    )
    server = landlord_server(("127.0.0.1", 0), served, built_from=BUILT_FROM)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        paths = {"clients": clients, "hashes": hashes}
        yield Running(server.server_address[1], credentials, tokens, hosting, paths, launches)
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


PINNED_IMAGE = "registry.example.test/made-up/toolchain@sha256:" + "ab" * 32
PROBE_IMAGE = "registry.example.test/made-up/probe@sha256:" + "cd" * 32
MEMBERS_FILES = {
    "README.md": ("100644", b"made-up readme\n"),
    "src/app.py": ("100644", b"print('made up')\n"),
    "bin/run": ("100755", b"#!/made/up\n"),
    "old.txt": ("100644", b"to be removed\n"),
    ".gitignore": ("100644", b"node_modules/\n*.log\n"),
}


class Clock:
    """The landlord's clock, which a test moves on."""

    def __init__(self, now=datetime(2026, 12, 15, 20, 0, tzinfo=UTC)):
        self.at = now

    def __call__(self):
        return self.at

    def move(self, seconds):
        self.at += timedelta(seconds=seconds)


@dataclass
class FakeCode:
    """A member's code at one commit: each path's mode and content."""

    files: dict[str, tuple[str, bytes]] = field(default_factory=lambda: dict(MEMBERS_FILES))
    asked: list[tuple[str, str]] = field(default_factory=list)
    failing: bool = False

    def tree(self, repository, commit):
        self.asked.append((repository.full_name, commit))
        if self.failing:
            raise VendorFailed("GitHub gave no tree")
        return {
            path: TreeEntry(mode, blob_id(content)) for path, (mode, content) in self.files.items()
        }

    def contents(self, repository, blobs):
        by_blob = {blob_id(content): content for _, content in self.files.values()}
        return {blob: by_blob[blob] for blob in blobs}


@dataclass
class FakeContainer:
    new: NewContainer
    root: Path
    networks: list[str]
    started: bool = False


def _timeout(docker, root, arguments):
    """coreutils' `timeout -k <s> <limit>s <command>`: runs the command, as the fake runs it."""
    _, _, _, *command = arguments
    return docker.programs[command[0]](root, command[1:])


def _id(docker, arguments):
    """`id -u` or `id -g`: the container process's uid or gid."""
    if docker.process_user is None:
        return 1, b"id: cannot find name for user ID\n"
    uid, gid = docker.process_user
    return 0, f"{uid if arguments == ['-u'] else gid}\n".encode()


def _remove(docker, root, arguments):
    assert arguments[:2] == ["-f", "--"]
    for path in arguments[2:]:
        (root / path).unlink(missing_ok=True)
    return 0, b""


class FakeDocker:
    """Docker, with each container's filesystem a folder under `root`. A command runs as one of
    `programs`, by its first argument, given the folder it runs in and its other arguments. Each
    method in `failing` raises `VendorFailed`; a probe exits `probe_exit`. `id` gives
    `process_user`'s uid or gid, or fails when it's None."""

    def __init__(self, root):
        self.root = root
        self.containers_: dict[str, FakeContainer] = {}
        self.networks_: dict[str, tuple[str, dict]] = {}
        self.failing: set[str] = set()
        self.probe_exit = REFUSED
        self.pulled: list[str] = []
        self.created: list[tuple[str, NewContainer]] = []
        self.executed: list[tuple[str, tuple[str, ...]]] = []
        self.put: list[bytes] = []
        self.kept_owners: list[bool] = []
        self.archived = 0
        self.process_user: tuple[int, int] | None = (1000, 1001)
        self.programs = {
            "id": lambda root, arguments: _id(self, arguments),
            "timeout": lambda root, arguments: _timeout(self, root, arguments),
            "rm": lambda root, arguments: _remove(self, root, arguments),
        }

    def _fail(self, what):
        if what in self.failing:
            raise VendorFailed(f"Docker answered 500 to {what}")

    def ensure_image(self, image):
        self._fail("ensure_image")
        self.pulled.append(image)

    def create_network(self, name, subnet, labels):
        self._fail("create_network")
        if name in self.networks_:
            raise VendorFailed("Docker answered 409 to POST /networks/create")
        self.networks_[name] = (subnet, dict(labels))

    def remove_network(self, name):
        self._fail("remove_network")
        self.networks_.pop(name, None)
        for container in self.containers_.values():
            if name in container.networks:
                container.networks.remove(name)

    def subnets(self):
        return frozenset(subnet for subnet, _ in self.networks_.values())

    def networks(self, label):
        return [
            Container(n, labels) for n, (_, labels) in self.networks_.items() if label in labels
        ]

    def create_container(self, name, new):
        self._fail("create_container")
        if name in self.containers_:
            raise VendorFailed("Docker answered 409 to POST /containers/create")
        if new.network not in self.networks_:
            raise VendorFailed("Docker answered 404 to POST /containers/create")
        root = self.root / name
        (root / new.folder.lstrip("/")).mkdir(parents=True, exist_ok=True)
        self.containers_[name] = FakeContainer(new, root, [new.network])
        self.created.append((name, new))

    def start(self, name):
        self._fail("start")
        self.containers_[name].started = True

    def wait(self, name, timeout):
        self._fail("wait")
        return self.probe_exit

    def _as_listed(self, name):
        container = self.containers_[name]
        networks = tuple(sorted(container.networks))
        return Container(name, dict(container.new.labels), networks, container.started)

    def inspect(self, name):
        self._fail("inspect")
        return self._as_listed(name) if name in self.containers_ else None

    def containers(self, label):
        return [self._as_listed(n) for n, c in self.containers_.items() if label in c.new.labels]

    def running_named(self, prefix):
        return [self._as_listed(n) for n in self.containers_ if n.startswith(prefix)]

    def remove_container(self, name):
        self._fail("remove_container")
        container = self.containers_.pop(name, None)
        if container is not None:
            shutil.rmtree(container.root)

    def disconnect(self, name, network):
        self.containers_[name].networks.remove(network)

    def put_archive(self, name, folder, archive, *, keep_owners=False):
        self._fail("put_archive")
        self.put.append(archive)
        self.kept_owners.append(keep_owners)
        into = self.containers_[name].root / folder.lstrip("/")
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                existing = into / member.name
                if existing.exists() and not existing.is_dir():
                    existing.chmod(0o600)
                    existing.unlink()
            tar.extractall(into, filter="tar")

    @contextmanager
    def archive(self, name, folder):
        self._fail("archive")
        self.archived += 1
        archived = io.BytesIO()
        path = self.containers_[name].root / folder.lstrip("/")
        with tarfile.open(fileobj=archived, mode="w") as tar:
            tar.add(path, arcname=path.name)
        archived.seek(0)
        yield archived

    def kind(self, name, path):
        self._fail("kind")
        found = self.containers_[name].root / path.lstrip("/")
        if not os.path.lexists(found):
            return None
        if found.is_symlink():
            return PathKind.SYMLINK
        return PathKind.FOLDER if found.is_dir() else PathKind.FILE

    def execute(self, name, command, folder, timeout, cap):
        self._fail("execute")
        self.executed.append((name, tuple(command)))
        root = self.containers_[name].root / folder.lstrip("/")
        code, output = self.programs[command[0]](root, list(command[1:]))
        return Executed(code, output[-cap:], len(output) > cap)


def fake_launches(tmp_path, docker=None, code=None, clock=None):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return Launches(
        docker=docker or FakeDocker(tmp_path / "docker"),
        code=code or FakeCode(),
        journal=Journal(state),
        settings=LaunchSettings(
            reserved=IPv4Network("10.240.0.0/16"),
            server=IPv4Address("10.0.0.1"),
            probe_port=443,
            probe_image=PROBE_IMAGE,
        ),
        now=clock or Clock(),
    )


def start_body(**changed):
    """A start's body for client-a's repository, with `changed` in place of its values."""
    return {
        "work": "made-up-work",
        "round": 1,
        "number": 1,
        "image": PINNED_IMAGE,
        "repository": "a-web",
        "commit": COMMIT,
        "cpu_millicores": 1000,
        "memory_mib": 2048,
        "time_limit_s": 600,
    } | changed


def started(landlord, **changed):
    """The launch's name, once client-a's start with `changed` is answered 200."""
    status, body = landlord.ask("/v1/launch/start", start_body(**changed))
    assert status == 200, body
    return json.loads(body)["launch"]


def until_done(landlord, path, body, client="client-a"):
    """The reply to an ask asked again while it's answered 202."""
    for _ in range(200):
        status, reply = landlord.ask(path, body, client=client)
        if status != 202:
            return status, reply
        time.sleep(0.02)
    raise AssertionError("the ask was still running")


@pytest.fixture
def docker(landlord):
    return landlord.launches.docker


class _DockerApi(http.server.BaseHTTPRequestHandler):
    api: "DockerApi"

    def _answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        api = self.api
        api.asked.append((self.command, self.path, self.rfile.read(length)))
        status, body, *headers = api.replies.pop(0)
        self.send_response(status)
        for name, value in headers[0] if headers else []:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _answer

    def log_message(self, format, *args):
        """Left out: the test reads what was asked."""


class _UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        request, _ = super().get_request()
        return request, ("local", 0)


@dataclass
class DockerApi:
    """Docker's Engine API on a Unix socket: each request's method, path, and body, and the
    replies it gives in turn, each a status, a body, and any headers."""

    path: str
    asked: list = field(default_factory=list)
    replies: list = field(default_factory=list)


@pytest.fixture
def docker_api():
    folder = tempfile.mkdtemp(dir="/tmp")
    api = DockerApi(f"{folder}/docker.sock")
    server = _UnixServer(api.path, type("Answering", (_DockerApi,), {"api": api}))
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield api
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(folder)
