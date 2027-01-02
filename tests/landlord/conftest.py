"""A landlord served on a real local socket, with fake vendors: no test makes a network call
beyond 127.0.0.1. Every credential and token is made when the tests run, so no file holds one."""

import http.client
import http.server
import json
import secrets
import shutil
import socket
import socketserver
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.placed_file import CredentialAnswer, PlacedFile
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.approved_releases import ApprovedReleases, ListAddress
from sds.landlord.client_list import ClientList
from sds.landlord.clients import Repository
from sds.landlord.coolify_version import CoolifysVersion
from sds.landlord.credentials import hash_of
from sds.landlord.health_checks import COOLIFY, DOCKER, Asked, HealthChecks, Reaped, free_disk
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.hold_moves import MoveHolder
from sds.landlord.journal import Journal
from sds.landlord.launches import Launches, LaunchSettings, Target
from sds.landlord.network_labels import CLIENT_LABEL, LANDLORDS, PURPOSE_LABEL
from sds.landlord.pace import Pace
from sds.landlord.proxy_off import ProxyOff
from sds.landlord.release_note import RELEASE_NOTE
from sds.landlord.running_release import RunningRelease
from sds.landlord.server import Landlord, landlord_server
from sds.landlord.settings import DEFAULT_LOGS_CAPS
from sds.landlord.setups import AppSetup, Deployments, HealthCheck, Limits
from sds.landlord.vendors import (
    AppBranch,
    IssuedToken,
    TreeEntry,
    VendorFailed,
)
from sds.modules.github.branch_writer import blob_id
from tests.fakes.docker.conftest import FakeDocker, FakeProxy
from tests.fakes.github.conftest import archive_of

COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER_COMMIT = "fedcba9876543210fedcba9876543210fedcba98"
BUILT_FROM = "89abcdef0123456789abcdef0123456789abcdef"
EXPIRES = datetime(2026, 12, 15, 21, 0, tzinfo=UTC)
# The proxy's container, made up.
PROXY = "made-up-proxy"
# Each client's landlord network, as the kit makes it.
LANDLORD_NETWORKS = {
    f"{client}-landlord": (subnet, {CLIENT_LABEL: client, PURPOSE_LABEL: LANDLORDS})
    for client, subnet in (("client-a", "10.240.249.0/24"), ("client-b", "10.240.248.0/24"))
}
# The public names the server's proxy serves that SDS's own containers call.
SERVED_HERE = ("id.example.test",)
LAUNCH_DNS = ("1.1.1.1", "1.0.0.1")
# The branch the hosting deploys each app from, by its uuid.
BRANCHES = {
    "appuuida1": AppBranch("made-up-owner/a-web", "main"),
    "appuuidb1": AppBranch("made-up-owner/b-web", "main"),
}

LIST = """
[clients.client-a.repositories.a-web]
repository = "made-up-owner/a-web"
installation = 101

[clients.client-a.apps]
a-web-app = "appuuida1"

[clients.client-a.public_names]
change_manager = ["change-manager-a.example.test"]
apps = ["web-a.example.test"]

[clients.client-a.share]
cpu_millicores = 4000
memory_mib = 8192

[clients.client-b.repositories.b-web]
repository = "made-up-owner/b-web"
installation = 202

[clients.client-b.apps]
b-web-app = "appuuidb1"

[clients.client-b.public_names]
change_manager = ["change-manager-b.example.test"]
apps = ["web-b.example.test"]

[clients.client-b.share]
cpu_millicores = 4000
memory_mib = 8192
"""


def record_table(client: str = "client-a", **changed: str) -> str:
    """`client`'s record as the landlord's list gives it, with `changed` in place of its values."""
    given = {"name": f"{client}-record", "uuid": f"recorduuid{client[-1]}1"}
    given |= {"database": "sds_record", "role": "sds_running"} | changed
    lines = [f'{key} = "{value}"' for key, value in given.items()]
    return "\n".join(["", f"[clients.{client}.record]", *lines, ""])


def made_up_credential() -> str:
    return "sdsl_" + secrets.token_urlsafe(32)


def made_up_token() -> str:
    return "ghs_" + secrets.token_urlsafe(27)


@dataclass
class FakeTokens:
    token: str = field(default_factory=made_up_token)
    asked: list[Repository] = field(default_factory=list)
    # Those among `asked` that were asked for to read alone.
    reads: list[Repository] = field(default_factory=list)
    failing: bool = False

    def read_token_for(self, repository: Repository) -> IssuedToken:
        self.reads.append(repository)
        return self.token_for(repository)

    def token_for(self, repository: Repository) -> IssuedToken:
        self.asked.append(repository)
        if self.failing:
            raise VendorFailed("GitHub gave no token")
        return IssuedToken(SecretValue(self.token), EXPIRES)


@dataclass
class FakeHosting:
    deployed: list[tuple[str, str]] = field(default_factory=list)
    variables: list[tuple[str, str, str]] = field(default_factory=list)
    restarted: list[str] = field(default_factory=list)
    logs_read: list[tuple[str, int]] = field(default_factory=list)
    logs: str = "made-up line one\nmade-up line two\n"
    engines: dict[str, str] = field(default_factory=dict)
    failing: bool = False
    branches: dict[str, AppBranch] = field(default_factory=lambda: dict(BRANCHES))
    branch_failing: bool = False
    branches_read: list[str] = field(default_factory=list)
    # Coolify's version, or None for one it doesn't give.
    runs: str | None = "4.7.13"
    versions_read: int = 0

    # The image the next start of each app that runs one runs, by its uuid; each time one was named
    # or started; what a start does with the app and that image; and whether a deployment is under
    # way.
    named: dict[str, str] = field(default_factory=dict)
    changes: list[tuple[str, ...]] = field(default_factory=list)
    starts: Callable[[str, str], None] = lambda app, image: None
    under_way: bool = False
    # Its health check of each app, none when it's off; and what it doesn't give of an app's setup,
    # if anything.
    health_check: HealthCheck | None = HealthCheck("/", 200)
    unread: str = ""

    def version(self) -> str:
        self.versions_read += 1
        if self.runs is None:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.runs

    def app_branch(self, app: str) -> AppBranch:
        self.branches_read.append(app)
        if self.branch_failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.branches[app]

    def deploy(self, app: str, commit: str) -> None:
        self.deployed.append((app, commit))
        if self.failing:
            raise VendorFailed("Coolify didn't start the deploy")

    def app_image(self, app: str) -> str:
        if app not in self.named:
            raise VendorFailed("the application doesn't run an image the landlord names")
        return self.named[app]

    def name_image(self, app: str, commit: str) -> None:
        self.changes.append(("name", app, commit))
        if self.failing:
            raise VendorFailed("Coolify didn't name the image in the application")
        self.named[app] = f"{self.named[app].partition(':')[0]}:{commit}"

    def start(self, app: str) -> None:
        self.changes.append(("start", app))
        if self.failing:
            raise VendorFailed("Coolify didn't start a deployment of the application")
        self.starts(app, self.named[app])

    def app_setup(self, app: str) -> AppSetup:
        if self.unread:
            raise VendorFailed(f"Coolify's reply doesn't give {self.unread} as it should")
        flags = dict.fromkeys(
            (
                "has_previews",
                "has_a_fixed_name",
                "has_a_fixed_address",
                "has_host_entries",
                "publishes_a_port",
                "has_more_names",
                "deploys_on_a_push",
            ),
            False,
        )
        return AppSetup(pin="HEAD", limits=Limits(500, 256), health=self.health_check, **flags)

    def deployments(self, app: str) -> Deployments:
        return Deployments(self.under_way, "finished")

    def set_variable(self, app: str, name: str, value: str) -> None:
        self.variables.append((app, name, value))
        if self.failing:
            raise VendorFailed("Coolify didn't set the variable")

    def restart(self, app: str) -> None:
        self.restarted.append(app)
        if self.failing:
            raise VendorFailed("Coolify didn't queue the restart")

    def app_logs(self, app: str, lines: int) -> str:
        return self._logs(app, lines)

    def database_logs(self, database: str, lines: int) -> str:
        return self._logs(database, lines)

    def database_engine(self, database: str) -> str:
        if self.failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.engines.get(database, "standalone-postgresql")

    def _logs(self, uuid: str, lines: int) -> str:
        self.logs_read.append((uuid, lines))
        if self.failing:
            raise VendorFailed("Coolify answered 500, not 200")
        return self.logs


@dataclass
class Running:
    port: int
    credentials: dict[str, str]
    tokens: FakeTokens
    hosting: FakeHosting
    paths: dict[str, object]
    launches: Launches
    served: Landlord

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


@contextmanager
def no_starts(seconds):
    """Docker's events, in which no container starts."""
    yield iter(())


def write_hashes(path, credentials):
    path.write_text(json.dumps({client: hash_of(value) for client, value in credentials.items()}))


@contextmanager
def running_landlord(
    tmp_path,
    tokens,
    hosting,
    launches=None,
    logs_caps=DEFAULT_LOGS_CAPS,
    backups=None,
    migrations=None,
    state_copies=None,
    credentials=None,
    pace=None,
):
    """A landlord served on 127.0.0.1 with `tokens`, `hosting`, and `launches` (a fake Docker and
    a fake member's code unless given), its list, its caps on logs, what its backups need and its
    migrations' limits, each none unless given, and a credential for each of two clients.
    Given their `credentials`, it starts on the list and the hashes already there."""
    clients, hashes = tmp_path / "clients.toml", tmp_path / "hashes.json"
    if credentials is None:
        credentials = {"client-a": made_up_credential(), "client-b": made_up_credential()}
        clients.write_text(LIST)
        write_hashes(hashes, credentials)
    launches = launches or fake_launches(tmp_path)

    def seconds():
        return launches.now().timestamp()

    listed = ClientList(clients, tmp_path / "state", launches.journal, SERVED_HERE)
    address = tmp_path / "heartbeat-address"
    nowhere = outbound(FakeSender())
    served = Landlord(
        clients=listed,
        hashes=hashes,
        tokens=tokens,
        hosting=hosting,
        launches=launches,
        logs_caps=logs_caps,
        served_here=SERVED_HERE,
        coolifys_version=CoolifysVersion(hosting.version),
        checks=HealthChecks(
            docker=Asked(DOCKER, lambda: launches.docker.subnets(), 300, seconds),
            coolify=Asked(COOLIFY, hosting.version, 300, seconds),
            reaper=Reaped(300, seconds),
            disk=lambda: free_disk(tmp_path, 1),
        ),
        heartbeat=Heartbeat(PlacedFile(address), outbound(FakeSender())),
        running_release=RunningRelease(
            ApprovedReleases(ListAddress("made-up-owner/sds", "main", "made-up.toml"), nowhere),
            lambda: [],
            tmp_path / "state" / RELEASE_NOTE,
            timedelta(days=1),
            Heartbeat(PlacedFile(tmp_path / "release-heartbeat-address"), nowhere),
            launches.now,
        ),
        proxy_off=ProxyOff(launches.docker, PROXY, listed, seconds),
        moves=MoveHolder(tmp_path / "state", listed, launches, no_starts, seconds),
        backups=backups,
        migrations=migrations,
        state_copies=state_copies,
        pace=pace or Pace(),
    )
    server = landlord_server(("127.0.0.1", 0), served, built_from=BUILT_FROM)
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        paths = {"clients": clients, "hashes": hashes, "heartbeat": address}
        port = server.server_address[1]
        yield Running(port, credentials, tokens, hosting, paths, launches, served)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def add_landlord_networks(docker, proxy=PROXY):
    """Each client's landlord network, and the proxy, on a network of Coolify's alone."""
    docker.networks_ |= LANDLORD_NETWORKS
    docker.others[proxy] = FakeProxy({"coolify": IPv4Address("10.0.1.9")})


def check_all_but_the_firewall(served):
    """What a landlord's schedules find of what they check in one pass, but the firewall's probe."""
    served.coolifys_version.look()
    served.checks.docker.ask_on_schedule()
    served.checks.coolify.ask_on_schedule()
    served.checks.reaper.finished()
    served.moves.hold_on_schedule()
    served.proxy_off.take_off()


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

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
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
    """A member's code at one commit: each path's mode and content. Every commit is on every
    branch but those in `off_branch`; a compare raises when `compare_failing`."""

    files: dict[str, tuple[str, bytes]] = field(default_factory=lambda: dict(MEMBERS_FILES))
    asked: list[tuple[str, str]] = field(default_factory=list)
    failing: bool = False
    off_branch: set[str] = field(default_factory=set)
    compare_failing: bool = False
    compared: list[tuple[str, str, str]] = field(default_factory=list)

    def is_on_branch(self, repository, branch, commit):
        self.compared.append((repository.full_name, branch, commit))
        if self.compare_failing:
            raise VendorFailed("GitHub answered 500, not 200")
        return commit not in self.off_branch

    def tree(self, repository, commit):
        self.asked.append((repository.full_name, commit))
        if self.failing:
            raise VendorFailed("GitHub gave no tree")
        return {
            path: TreeEntry(mode, blob_id(content)) for path, (mode, content) in self.files.items()
        }

    def contents(self, repository, commit, tree, *, under=""):
        folder = f"{under}/" if under else ""
        return {path: self.files[path][1] for path in tree if path.startswith(folder)}


REPOSITORY = Repository("made-up-owner/a-web", 101)
ARCHIVE_TOKEN = "made-up-archive-token"
ARCHIVE_ADDRESS = (
    f"https://codeload.github.com/made-up-owner/a-web/legacy.tar.gz/{COMMIT}?token={ARCHIVE_TOKEN}"
)


def tree_reply(files):
    tree = [
        {"path": p, "mode": m, "type": "blob", "sha": blob_id(c), "size": len(c)}
        for p, (m, c) in files.items()
    ]
    return json_reply(200, {"tree": tree, "truncated": False})


class FakeGitHubCode:
    """GitHub's git API and its archive host for one commit's `files`, answered by each request's
    address and recorded in `sent`. `archive` and `redirect` stand in for its own replies."""

    def __init__(self, files, archive=None, redirect=None):
        self.files = files
        self.archive = Reply(200, archive_of(files) if archive is None else archive)
        self.redirect = redirect or Reply(302, b"", ARCHIVE_ADDRESS)
        self.sent = []
        self.caps = {}
        self.blobs = {blob_id(content): content for _, content in files.values()}

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append(Sent(method, url, dict(headers), body or b""))
        self.caps[url] = largest_body
        if "/git/trees/" in url:
            return tree_reply(self.files)
        if "/git/blobs/" in url:
            return Reply(200, self.blobs[url.rsplit("/", 1)[1]])
        if url == f"https://api.github.com/repos/{REPOSITORY.full_name}/tarball/{COMMIT}":
            return self.redirect
        assert url == ARCHIVE_ADDRESS, "nothing else is asked for"
        return self.archive


def fake_launches(tmp_path, docker=None, code=None, clock=None):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return Launches(
        docker=docker or FakeDocker(tmp_path / "docker"),
        code=code or FakeCode(),
        journal=Journal(state),
        settings=LaunchSettings(
            launch_range=IPv4Network("10.240.0.0/17"),
            server=IPv4Address("10.0.0.1"),
            probe_port=22,
            published_port=443,
            private_target=Target(IPv4Address("169.254.169.254"), 80),
            dns=LAUNCH_DNS,
            probe_image=PROBE_IMAGE,
            launch_images=(PINNED_IMAGE,),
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
        if not isinstance(body, bytes):
            self._stream(body)
            return
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _stream(self, pieces):
        self.send_header("Connection", "close")
        self.end_headers()
        for piece in pieces:
            self.wfile.write(piece)
            self.wfile.flush()
        self.close_connection = True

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
    replies it gives in turn, each a status, a body, and any headers. A body that isn't bytes
    is its pieces, each sent as it comes."""

    path: str
    asked: list = field(default_factory=list)
    replies: list = field(default_factory=list)


@pytest.fixture
def socket_path():
    """A path for a Unix socket, with nothing there. The system limits its length, and macOS's own
    temporary folder, which `tmp_path` is in, uses most of it, so it's in `/tmp`."""
    folder = tempfile.mkdtemp(dir="/tmp")
    yield f"{folder}/docker.sock"
    shutil.rmtree(folder)


@pytest.fixture
def docker_api(socket_path):
    api = DockerApi(socket_path)
    server = _UnixServer(api.path, type("Answering", (_DockerApi,), {"api": api}))
    thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    thread.start()
    try:
        yield api
    finally:
        server.shutdown()
        server.server_close()
