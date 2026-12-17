"""The instance, the landlord, and Change Manager, started together as each starts in production,
each serving HTTP on a localhost port of its own, with fakes for everything outside SDS.

- The record is a PostgreSQL database of its own, migrated, with the running part's role, whose
  password is the one the fake Bitwarden holds.
- The landlord is built by its entry point's `landlord_from`, from settings in its environment,
  with its list, its credential hashes, the GitHub App's key, and Coolify's token in placed files,
  and served by its own server, with the reaper running.
- The instance's settings are read from a configuration file by its start's reader. Its outside
  parts are built by its start's `outside_parts`, from the placed Bitwarden token, the placed
  landlord credential, and the Warden's stop file (D-168); the parts nothing stores yet
  (`sds.instance.not_yet`) are given here: one client, one npm member and its locked version, what's
  known of it, its footprint, and its repository. It's wired by `wire`, and its runner's loop runs
  on a thread. Its paths, which nothing in its start serves yet, are the web application, built from
  its settings' login checkers and served by uvicorn.
- Change Manager is started by its entry point's `main`, from a configuration file, the build's
  commit, and its placed credential, and served by uvicorn with its own server configuration.

Every request any of them sends goes through the outbound guard to one `Router`, which stands
where the HTTPS sender stands: a request for one of the three goes on over HTTP to its port, and
one for GitHub, Coolify, the member's app, the npm registry, the login service, or alert-hub goes to
its fake. Docker is the fake Docker, as the landlord calls it, with a fake npm. Bitwarden is the
fake SDK. The test's client signs in at Change Manager through the login service's token address,
and answers in its pages, as a browser does. Every secret is made when the tests run.
"""

import http.client
import json
import os
import secrets
import socket
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit

import pytest
import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from sds.change_manager.run import main as change_manager_main
from sds.change_manager.run import server_config
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    login_token_checker,
    wardens_login_token_checker,
)
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance.member_stations import MemberRepository
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import (
    ALERT_HUB_HOST,
    ALERT_HUB_TOKEN_SECRET,
    CLIENT_NAME,
    LANDLORD_HOST,
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PASSWORD_SECRET,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.instance.run_settings import PASS_EVERY
from sds.instance.runner import Runner
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.web.application import web_application
from sds.instance.wiring import Wired, wire
from sds.intake.restart_settings import HOUSE_RULE_4_OFF
from sds.landlord.__main__ import landlord_from
from sds.landlord.credentials import hash_of
from sds.landlord.reaper import reap_every
from sds.landlord.server import landlord_server
from sds.landlord.settings import settings_from
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.footprint import Deploys, MakePart
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.modules.bitwarden.settings import ORGANIZATION, SDS_PROJECT
from sds.modules.github.reader import ENTRIES_KEY, LOCK_FILE, MANIFEST
from sds.modules.github.repository import Repository as GitHubRepository
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE
from sds.modules.toolchain.npm import LOCK_ONLY
from sds.record.access import let_read_and_add
from sds.record.engine import open_engine
from sds.record.member_entries import MemberName
from sds.record.migrate import migrate
from sds.watch_and_report.wait import WAIT
from tests.change_manager.conftest import (
    CHANGE_MANAGER_ADDRESS_VALUE,
    INSTANCE,
    TOKEN_ADDRESS,
    good_setting_lines,
)
from tests.fakes.alert_hub.conftest import FakeAlertHub
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, secret
from tests.fakes.docker.conftest import FakeDocker
from tests.fakes.github.conftest import HOST as GITHUB_HOST
from tests.fakes.github.conftest import GitHub, Repository
from tests.fakes.hosting.conftest import HEALTH_PATH, VERSION_PATH, App, Coolify
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    LOGIN_HOST,
    login_service,
)
from tests.identity_and_secrets.conftest import LOGIN as THE_CLIENTS_LOGIN
from tests.instance.start.conftest import values
from tests.instance.web.conftest import ErrorSetup
from tests.record.conftest import Server, read_test_address

__all__ = ["login_service", "values"]

CLIENT = Client(name="client-a", identification="a passkey")
MEMBER = Member(name="member-a", client=CLIENT)
DEPENDENCY, LOCKED, LATEST = "left-pad", "1.3.0", "1.3.1"
OWNER, NAME = "made-up-owner", "a-web"
REPOSITORY, APP, APP_UUID, INSTALLATION = "a-web", "a-web-app", "appuuida1", 101
APP_HOST = "app.example.test"
LANDLORD = "landlord.example.test"
COOLIFY = "coolify.example.test"
REGISTRY = "registry.npmjs.org"
ALERTS = "alerts.example.test"
CHANGE_MANAGER_ORIGIN = f"https://{urlsplit(CHANGE_MANAGER_ADDRESS_VALUE).netloc}"
# The runner's wait between passes, in seconds: the instance's setting's least is 5.
PASS_WAIT = 0.05
# The longest a test waits for the work to reach where it's going, in seconds.
LONGEST_WAIT = 40.0

LOCKED_ENTRY = f"node_modules/{DEPENDENCY}"
THE_MANIFEST = {"name": NAME, "version": "1.0.0", "dependencies": {DEPENDENCY: f"^{LOCKED}"}}
THE_LOCK = {
    "name": NAME,
    "lockfileVersion": 3,
    ENTRIES_KEY: {
        "": {"name": NAME, "version": "1.0.0", "dependencies": {DEPENDENCY: f"^{LOCKED}"}},
        LOCKED_ENTRY: {"version": LOCKED},
    },
}


class Router:
    """Stands where the HTTPS sender stands, for every part, and hands each request to the
    handler for its host. A request no handler answers is kept in `unanswered`, and gets a 404."""

    def __init__(self):
        self.hosts: dict[str, Callable] = {}
        self.unanswered: list[tuple[str, str]] = []

    def __call__(self, method, url, headers, body, timeout):
        handler = self.hosts.get(urlsplit(url).hostname or "")
        reply = None if handler is None else handler(method, url, dict(headers), body, timeout)
        if reply is None:
            self.unanswered.append((method, url))
            return Reply(404, b'{"message": "Not Found"}')
        return reply


class Served:
    """Sends a request on over HTTP to a part served on a localhost port."""

    def __init__(self, port):
        self.port = port

    def __call__(self, method, url, headers, body, timeout):
        parts = urlsplit(url)
        target = parts.path + (f"?{parts.query}" if parts.query else "")
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(method, target, body=body, headers=headers)
            reply = connection.getresponse()
            return Reply(reply.status, reply.read())
        finally:
            connection.close()


class Uvicorn:
    """An application served by uvicorn with `config`, on a localhost port, on a thread."""

    def __init__(self, config):
        self.listening = socket.socket()
        self.listening.bind(("127.0.0.1", 0))
        self.port = self.listening.getsockname()[1]
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(
            target=self.server.run, kwargs={"sockets": [self.listening]}, daemon=True
        )
        self.thread.start()

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)
        self.listening.close()


def until(condition, what, seconds=LONGEST_WAIT):
    """`condition`'s first answer that isn't false or None, asked again until `seconds` pass."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = condition()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError(f"waited {seconds} seconds for {what}")


def json_reply(status, body):
    return Reply(status, json.dumps(body).encode())


def registry(method, url, headers, body, timeout):
    """The npm registry: the dependency's latest is one patch past its locked version, and no
    advisory is known."""
    path = urlsplit(url).path
    if (method, path) == ("GET", f"/{DEPENDENCY}/latest"):
        return json_reply(200, {"name": DEPENDENCY, "version": LATEST})
    if (method, path) == ("POST", "/-/npm/v1/security/advisories/bulk"):
        return json_reply(200, {})
    return None


def npm(root, arguments):
    """npm's lock-only install, as the fake Docker runs it in the member's copy: the manifest's
    spec and the lock file's entry move to the version asked, keeping the spec's prefix."""
    assert arguments[:3] == ["install", f"{DEPENDENCY}@{LATEST}", "--ignore-scripts"]
    assert LOCK_ONLY in arguments and "--save-prefix=^" in arguments
    spec = f"^{LATEST}"
    manifest = json.loads((root / MANIFEST).read_text())
    manifest["dependencies"][DEPENDENCY] = spec
    lock = json.loads((root / LOCK_FILE).read_text())
    lock[ENTRIES_KEY][""]["dependencies"][DEPENDENCY] = spec
    lock[ENTRIES_KEY][LOCKED_ENTRY]["version"] = LATEST
    (root / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    (root / LOCK_FILE).write_text(json.dumps(lock, indent=2) + "\n")
    return 0, b"the lock file was written\n"


class LoginService:
    """The login service: its keys at the keys address, and at its token address an ID token for
    a code it issued, signed by `service`'s key, for the client's login, with the sign-in's
    nonce."""

    def __init__(self, service):
        self.service = service
        self.codes: dict[str, str] = {}

    def issue(self, nonce):
        code = secrets.token_urlsafe(16)
        self.codes[code] = nonce
        return code

    def __call__(self, method, url, headers, body, timeout):
        if (method, url) == ("GET", KEYS_ADDRESS):
            return json_reply(200, self.service.published())
        if (method, url) == ("POST", TOKEN_ADDRESS):
            nonce = self.codes.pop(dict(parse_qsl(body.decode()))["code"])
            token = self.service.token(self.service.claims(nonce=nonce))
            return json_reply(200, {"id_token": token.reveal(), "token_type": "Bearer"})
        return None


class Browser:
    """The test's client's browser at Change Manager: it keeps its cookies and sends its origin.
    Change Manager's cookies are `Secure`, and it's served over HTTP here, so the browser keeps
    them by hand."""

    def __init__(self, port, login):
        self.port = port
        self.login = login
        self.cookies: dict[str, str] = {}

    def request(self, method, path, body=None, headers=None):
        given = {"Origin": CHANGE_MANAGER_ORIGIN, **(headers or {})}
        if self.cookies:
            given["Cookie"] = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request(method, path, body=body, headers=given)
            reply = connection.getresponse()
            for cookie in reply.headers.get_all("set-cookie") or []:
                name, _, value = cookie.split(";", 1)[0].partition("=")
                if "max-age=0" in cookie.lower():
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = value
            return reply.status, reply.headers, reply.read().decode()
        finally:
            connection.close()

    def sign_in(self):
        """Signs in as the client's login, through the login service."""
        status, headers, _ = self.request("GET", "/sign-in")
        assert status == 303
        started = dict(parse_qsl(urlsplit(headers["location"]).query))
        code = self.login.issue(started["nonce"])
        callback = urlsplit(started["redirect_uri"]).path
        query = urlencode({"state": started["state"], "code": code})
        status, _, _ = self.request("GET", f"{callback}?{query}")
        assert status == 303

    def post_form(self, path, fields):
        form = {"Content-Type": "application/x-www-form-urlencoded"}
        return self.request("POST", path, urlencode(fields).encode(), form)


class Members:
    """The parts nothing stores yet, for one client with one npm member: its locked version,
    no directive or house rule that covers an update, no version limit, its footprint, and its
    repository."""

    def members(self):
        return Portfolio(CLIENT, [MEMBER])

    def npm_members(self):
        return (MemberName.of(MEMBER),)

    def locked_versions(self, member):
        return {DEPENDENCY: LOCKED}

    def read(self, client, member):
        return MEMBER, Known(directives=(), house_rule_kinds=HOUSE_RULE_KINDS, turned_off=())

    def limits(self, member):
        return MEMBER, ()

    def release_part(self, member):
        return MEMBER, Deploys(
            member=MEMBER,
            app=APP,
            running_commit_host=APP_HOST,
            running_commit_path=VERSION_PATH,
            health_host=APP_HOST,
            health_path=HEALTH_PATH,
        )

    def make_part(self, member):
        return MEMBER, MakePart(MEMBER, REPOSITORY)

    def repository_of(self, member):
        return MemberRepository(GitHubRepository(OWNER, NAME), REPOSITORY)


class NeverSent:
    """A model, which an update never calls."""

    def send(self, conversation):
        raise AssertionError("a model was sent a conversation")


@dataclass
class Running:
    """The three parts, running, and the fakes they reach."""

    wired: Wired
    browser: Browser
    router: Router
    repository: Repository
    coolify: Coolify
    app: App

    def work(self):
        """The one work in the record, once there is one."""
        return until(lambda: next(iter(self.wired.works.works()), None), "a work")

    def entries(self, kind=None):
        found = self.wired.works.entries(self.work())
        return [entry for entry in found if kind is None or type(entry) is kind]


def now():
    return datetime.now(UTC)


def write_placed(path, text):
    """A placed file: read-only, for the process's user alone (D-168)."""
    path.write_text(text)
    path.chmod(0o400)


def configuration(path, lines):
    path.write_text("".join(f"{name} = {value}\n" for name, value in lines.items()))
    return path


def started_record(stack, password):
    """A migrated record of its own, whose running role signs in with `password`: its server's
    address, its database, and the running role's name."""
    server = Server(read_test_address(os.environ))
    stack.callback(server.drop_everything)
    server.make_roles()
    for role in (server.owner, server.running):
        server.run(f"ALTER ROLE {role} PASSWORD '{password}'")
    database = server.make_database()
    owner = server.url.set(database=database.name, username=server.owner, password=password)
    engine = open_engine(owner.render_as_string(hide_password=False))
    migrate(engine)
    with engine.begin() as connection:
        let_read_and_add(connection, server.running)
    engine.dispose()
    return server.url, database.name, server.running


def started_landlord(stack, folder, router, landlord_credential, lists_the_app):
    """The landlord on a localhost port, with the reaper running. Its list names the member's
    repository, and the app too when `lists_the_app`."""
    app_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = app_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    folder.mkdir()
    (folder / "state").mkdir()
    write_placed(folder / "app-key", pem.decode().strip())
    write_placed(folder / "coolify-token", f"made-up-coolify-{secrets.token_hex(16)}")
    apps = f'{APP} = "{APP_UUID}"\n' if lists_the_app else ""
    (folder / "clients.toml").write_text(
        f"[clients.{CLIENT.name}.repositories.{REPOSITORY}]\n"
        f'repository = "{OWNER}/{NAME}"\ninstallation = {INSTALLATION}\n'
        f"[clients.{CLIENT.name}.apps]\n{apps}"
        f"[clients.{CLIENT.name}.share]\ncpu_millicores = 4000\nmemory_mib = 8192\n"
    )
    (folder / "hashes.json").write_text(json.dumps({CLIENT.name: hash_of(landlord_credential)}))
    settings = settings_from(
        {
            "SDS_LANDLORD_COMMIT": "8" * 40,
            "SDS_LANDLORD_CLIENTS": str(folder / "clients.toml"),
            "SDS_LANDLORD_CREDENTIAL_HASHES": str(folder / "hashes.json"),
            "SDS_LANDLORD_GITHUB_APP_ID": "12345",
            "SDS_LANDLORD_GITHUB_APP_KEY_FILE": str(folder / "app-key"),
            "SDS_LANDLORD_COOLIFY_HOST": COOLIFY,
            "SDS_LANDLORD_COOLIFY_TOKEN_FILE": str(folder / "coolify-token"),
            "SDS_LANDLORD_DOCKER_SOCKET": str(folder / "docker.sock"),
            "SDS_LANDLORD_STATE": str(folder / "state"),
            "SDS_LANDLORD_LAUNCH_RANGE": "10.240.0.0/16",
            "SDS_LANDLORD_SERVER_ADDRESS": "10.0.0.1",
            "SDS_LANDLORD_PROBE_PORT": "443",
            "SDS_LANDLORD_PROBE_IMAGE": "registry.example.test/probe@sha256:" + "cd" * 32,
        }
    )
    docker = FakeDocker(folder / "docker")
    docker.programs["npm"] = npm
    landlord = landlord_from(settings, router, docker)
    reaping = threading.Event()
    threading.Thread(target=reap_every, args=(landlord.launches, reaping), daemon=True).start()
    stack.callback(reaping.set)
    server = landlord_server(("127.0.0.1", 0), landlord, built_from=settings.commit)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    stack.callback(server.server_close)
    stack.callback(server.shutdown)
    return server.server_address[1]


def instance_settings(path, values, record):
    """The instance's settings, read from a configuration file of the made-up values, naming the
    record, the hosts, and the login service the test starts."""
    address, database, role = record
    lines = values | {
        RECORD_HOST.name: f'"{address.host}"',
        RECORD_PORT.name: str(address.port or 5432),
        RECORD_DATABASE.name: f'"{database}"',
        RECORD_ROLE.name: f'"{role}"',
        CLIENT_NAME.name: f'"{CLIENT.name}"',
        ALERT_HUB_HOST.name: f'"{ALERTS}"',
        LANDLORD_HOST.name: f'"{LANDLORD}"',
        LOGIN_SERVICE.name: f'"{ISSUER}"',
        PUBLISHED_KEYS.name: f'"{KEYS_ADDRESS}"',
        CHANGE_MANAGER.name: f'"{AUDIENCE}"',
        LOGIN.name: f'"{THE_CLIENTS_LOGIN}"',
        PASS_EVERY.name: "5",
        WAIT.name: "1",
        # House rule 4's lane reads nothing here: the update's test counts every read of the app.
        HOUSE_RULE_4_OFF.name: f'["{MEMBER.name}"]',
    }
    return read_the_instances_settings(configuration(path, lines))


def made_up_bitwarden(settings, password):
    """The fake SDK, holding the record's password and alert-hub's token in SDS's own project."""
    sdk = FakeSdk()
    organization, project = settings.value_of(ORGANIZATION), settings.value_of(SDS_PROJECT)
    for setting, value in (
        (RECORD_PASSWORD_SECRET, password),
        (ALERT_HUB_TOKEN_SECRET, f"made-up-alert-hub-{secrets.token_hex(16)}"),
    ):
        secret_id = settings.value_of(setting)
        sdk.replies[secret_id] = secret(secret_id, organization, project, value)
    return sdk


def started_instance(stack, folder, router, settings, sdk):
    """The instance wired and its runner's loop running, as its start does, with the parts nothing
    stores yet given. The landlord's credential is placed in `folder` beforehand."""
    token_file, stop_file = folder / "bitwarden-token", folder / "wardens-stop"
    write_placed(token_file, a_token().reveal())
    stop_file.write_text("clear\n")
    outside = outside_parts(
        settings,
        token_file=token_file,
        sdk=lambda api, identity: sdk,
        outbound=Outbound(router, sleep=time.sleep),
        stop_file=stop_file,
        landlord_credential_file=folder / "landlord-credential",
    )
    members = Members()
    outside = replace(
        outside,
        members=members.members,
        npm=members,
        whats_known=members,
        version_limits=members,
        release_parts=members,
        make_parts=members,
        repositories=members,
        model=NeverSent(),
    )
    assert outside.launch_image == NPM_LAUNCH_IMAGE
    wired = wire(settings, outside, clock=now)
    ending = threading.Event()
    runner = Runner(wired, now, wait=lambda seconds: ending.wait(PASS_WAIT))
    looping = threading.Thread(target=runner.run, args=(ending,), daemon=True)
    looping.start()
    stack.callback(looping.join, 10)
    stack.callback(ending.set)
    return wired, outside


def running_engine(record, password):
    """The record's database, opened as the running part."""
    address, database, role = record
    running = address.set(database=database, username=role, password=password)
    return open_engine(running.render_as_string(hide_password=False))


def instance_paths(settings, wired, outside, router, engine, credential):
    """The instance's paths, as the web application, built from its settings."""
    keys = Outbound(router, sleep=time.sleep)
    return web_application(
        "1" * 40,
        engine,
        wired.sender,
        ErrorSetup(),
        checker=login_token_checker(settings, keys),
        wardens_checker=wardens_login_token_checker(settings, keys),
        credential=ChangeManagerCredential([fingerprint_of(credential)]),
        record=outside.record,
        members=outside.members,
        clock=now,
        limits=wired.orchestrator.limits,
    )


def started_change_manager(folder, router, credential):
    """Change Manager, from its entry point, served by uvicorn with its own configuration."""
    commit_file = folder / "commit"
    commit_file.write_text("2" * 40)
    credential_file = folder / "change-manager-credential"
    write_placed(credential_file, credential)
    served = []
    code = change_manager_main(
        ["--settings", str(configuration(folder / "change-manager.toml", good_setting_lines()))],
        commit_file=commit_file,
        credential_file=credential_file,
        sender=router,
        serve=served.append,
    )
    assert code == 0
    return Uvicorn(server_config(served[0]))


def fakes(router, login_service):
    """The member's repository, with its manifest and lock file on its default branch, and the
    fakes for GitHub, Coolify, the member's app, the npm registry, the login service, and
    alert-hub, each joined to `router` at its host."""
    repository = Repository(OWNER, NAME)
    head = repository.commit_files(
        {
            MANIFEST: ("100644", json.dumps(THE_MANIFEST, indent=2).encode()),
            LOCK_FILE: ("100644", json.dumps(THE_LOCK, indent=2).encode()),
        }
    )
    repository.branches[repository.default] = head
    app = App(head)
    coolify = Coolify({APP_UUID: app})
    login = LoginService(login_service)
    alerts = FakeAlertHub()
    alerts.answer({"status": "accepted", "id": str(uuid.uuid4()), "outcome": "created"})
    router.hosts |= {
        GITHUB_HOST: GitHub(repository),
        COOLIFY: coolify,
        APP_HOST: app,
        REGISTRY: registry,
        LOGIN_HOST: login,
        ALERTS: alerts,
    }
    return repository, app, coolify, login


@pytest.fixture
def start(tmp_path, values, login_service):
    """Starts the three parts, once in a test, the landlord listing the member's app unless
    `lists_the_app` is false, and gives them as `Running`. Each is stopped after the test."""
    with ExitStack() as stack:

        def started(lists_the_app=True):
            router = Router()
            repository, app, coolify, login = fakes(router, login_service)
            password = secrets.token_urlsafe(16)
            record = started_record(stack, password)
            landlord_credential = "sdsl_" + secrets.token_urlsafe(32)
            port = started_landlord(
                stack, tmp_path / "landlord", router, landlord_credential, lists_the_app
            )
            router.hosts[LANDLORD] = Served(port)
            write_placed(tmp_path / "landlord-credential", landlord_credential)
            settings = instance_settings(tmp_path / "instance.toml", values, record)
            sdk = made_up_bitwarden(settings, password)
            wired, outside = started_instance(stack, tmp_path, router, settings, sdk)
            credential = f"made-up-change-manager-{secrets.token_hex(16)}"
            engine = running_engine(record, password)
            stack.callback(engine.dispose)
            paths = instance_paths(settings, wired, outside, router, engine, credential)
            instance = Uvicorn(uvicorn.Config(paths, log_config=None, access_log=False))
            stack.callback(instance.stop)
            router.hosts[INSTANCE] = Served(instance.port)
            change_manager = started_change_manager(tmp_path, router, credential)
            stack.callback(change_manager.stop)
            for served in (instance, change_manager):
                until(lambda served=served: served.server.started, "uvicorn to start")
            browser = Browser(change_manager.port, login)
            return Running(wired, browser, router, repository, coolify, app)

        yield started
