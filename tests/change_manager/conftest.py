"""Change Manager's caller under test, over the outbound guard, with a made-up instance in place of
the HTTPS sender, or with the real instance's web application.

The made-up instance gives the reply a test sets, or, for a whole record (`read_body`), the page,
the one work, or the one onboarding of it that a read asks for; and it keeps each request it's
handed. The real one is
`sds.instance.web.application.web_application`, built from its inputs as `tests/instance/web/`
builds it: a login checker that knows one token, Change Manager's credential, an in-memory record,
the client's members, and a clock. Each request the guard sends goes to it
through FastAPI's test client, so nothing reaches a network.

Change Manager's application is built from its parts: inert, with a login service and an instance
that give every request a 404, for the routes that don't sign in; to the made-up login service and
the made-up instance, through a test client on Change Manager's own https address; or with a route
that raises, for its answer to a server error.

The real instance's application can also check its login tokens with the real login token check,
over the made-up login service's published keys, so a person signed in at the made-up login service
is the person the instance names.

Change Manager's settings are written to a configuration file of made-up values, with a line
changed or left out where a test says.

A sign-in goes to a made-up login service in place of the HTTPS sender: it publishes the keys of
`tests/identity_and_secrets/conftest.py`'s login service, and gives the token reply a test names to
a POST to its token address, keeping each request.

Every secret here is made when the tests run, and no file holds one.
"""

import json
import logging
import secrets
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from sds.change_manager.application import change_manager_application
from sds.change_manager.caller import Caller, Work
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.sessions import Sessions
from sds.change_manager.settings import (
    CHANGE_MANAGER_ADDRESS,
    INSTANCE_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_TOKEN,
    read_change_managers_settings,
)
from sds.change_manager.sign_in import SignIn
from sds.change_manager.sign_in_parts import sign_in_parts, wardens_sign_in_parts
from sds.change_manager.wardens_view import WardensSignIn
from sds.checks.result import Answer, Result
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.heartbeat import SetUp
from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_VIEW,
)
from sds.identity_and_secrets.login_tokens import LoginTokenChecker
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.private_hosts import Private, PrivateHost
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.web import wire
from sds.instance.web.application import web_application
from sds.instance.web.record_reply import work_reply
from sds.instance.web.wire import ANSWERS, CLIENTS_READS
from sds.intake.answers import Refusal, Taken
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
from sds.record.onboardings import Onboardings
from sds.record.read_the_record import ShownVersion, ShownWork
from sds.record.samples import VERSION
from tests.decide.conftest import KnowsOneToken, proposed, requested
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    LOGIN,
    LOGIN_HOST,
    KeysSender,
    keys_reply,
    login_service,
)
from tests.identity_and_secrets.placed_file.conftest import source_of
from tests.identity_and_secrets.wardens_login.conftest import WARDENS_AUDIENCE
from tests.instance.conftest import HOST as ALERTS_HOST
from tests.instance.conftest import MADE_UP_TOKEN, MadeUpAlertHub
from tests.instance.web.conftest import BUILD, LOOK, UNUSED_DATABASE, ErrorSetup, Failing
from tests.orchestrator.conftest import Flow, InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord
from tests.record.reading.conftest import PORTFOLIO

__all__ = ["Failing", "login_service"]

INSTANCE = "client-a-instance"
THE_INSTANCE = PrivateHost(Private.INSTANCE, INSTANCE)
INSTANCE_URL = f"http://{INSTANCE}:8000"
WORK = "work-made-up-1"


def to_the_instance(sender):
    """The outbound guard as Change Manager's entry point builds it, over `sender`."""
    return Outbound(sender, sleep=lambda seconds: None, private=THE_INSTANCE)


A_WHOLE_RECORD = {wire.WORKS, wire.UNREAD, wire.ONBOARDINGS, wire.EXPOSURES}


def listed(work):
    """A whole work as a page lists it."""
    may_accept = (work[wire.PLACE] or {}).get(wire.MAY_ACCEPT)
    waits = may_accept or any(version[wire.MAY_ANSWER] for version in work[wire.VERSIONS])
    return {
        wire.WORK: work[wire.WORK],
        wire.MEMBER: work[wire.MEMBER][wire.NAME],
        wire.WAITS_FOR: wire.THE_CLIENT if waits else None,
    }


def page_body(record):
    """A whole record's one page."""
    works = [listed(work) for work in record[wire.WORKS]]
    return {
        wire.PAGE: 1,
        wire.PAGES: 1,
        wire.WAITING: [work for work in works if work[wire.WAITS_FOR] is not None],
        wire.WORKS: works,
        wire.UNREAD: record[wire.UNREAD],
        wire.ONBOARDINGS: [
            {key: each[key] for key in (wire.MEMBER, wire.MAY_ANSWER)}
            for each in record[wire.ONBOARDINGS]
        ],
        wire.EXPOSURES: record[wire.EXPOSURES],
    }


def named(items, key, name):
    return next((item for item in items if item[key] == name), None)


def reply_from(record, url):
    """What a read at `url` gives of a whole record, as the instance's reads give it."""
    asked = urlsplit(url)
    query = parse_qs(asked.query, keep_blank_values=True)
    body = {}
    if asked.path.endswith("/work"):
        [name] = query[wire.WORK]
        parts = {wire.WORK: wire.WORKS, wire.UNREAD: wire.UNREAD, wire.EXPOSURE: wire.EXPOSURES}
        body = {part: named(record[whole], wire.WORK, name) for part, whole in parts.items()}
        none = Refusal.NO_SUCH_WORK
    elif asked.path.endswith("/onboarding"):
        [name] = query[wire.MEMBER]
        body = {wire.ONBOARDING: named(record[wire.ONBOARDINGS], wire.MEMBER, name)}
        none = Refusal.NO_ONBOARDING
    else:
        assert query == {wire.PAGE: ["1"]}
        return Reply(200, json.dumps(page_body(record)).encode())
    if not any(body.values()):
        refused = {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: none.name}
        return Reply(400, json.dumps(refused).encode())
    return Reply(200, json.dumps(body).encode())


@dataclass
class MadeUpInstance:
    """Stands where the HTTPS sender stands. Gives `reply` to every request, or what `record` holds
    of what a read asks for, or raises `raises`."""

    reply: Reply = field(default_factory=lambda: Reply(200, b"{}"))
    record: dict | None = None
    raises: Exception | None = None
    sent: list[tuple[str, str, dict, bytes | None]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, dict(headers), body))
        if self.raises is not None:
            raise self.raises
        return self.reply if self.record is None else reply_from(self.record, url)

    def replies(self, status, body):
        """Give `body`, as JSON unless it's bytes, with `status`; or, for a whole record, what each
        read asks for."""
        self.record = None
        if status == 200 and type(body) is dict and body.keys() == A_WHOLE_RECORD:
            self.record = json.loads(json.dumps(body))
            return
        self.reply = Reply(status, body if type(body) is bytes else json.dumps(body).encode())


@dataclass
class AnswersAfterReading(MadeUpInstance):
    """The made-up instance, giving `answer_reply` to an answer, and `reply` to a read."""

    answer_reply: Reply = field(default_factory=lambda: Reply(200, b'{"taken": "stored"}'))

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        if url.endswith(ANSWERS):
            self.sent.append((method, url, dict(headers), body))
            return self.answer_reply
        return super().__call__(method, url, headers, body, timeout)

    def answers(self, status, body):
        """Give `body`, as JSON unless it's bytes, with `status`, to an answer."""
        self.answer_reply = Reply(
            status, body if type(body) is bytes else json.dumps(body).encode()
        )

    def answers_sent(self):
        return [sent for sent in self.sent if sent[1].endswith(ANSWERS)]


@pytest.fixture
def token():
    return SecretValue(f"made-up-token-{secrets.token_hex(16)}")


@pytest.fixture
def credential_text():
    return f"made-up-credential-{secrets.token_hex(16)}"


@pytest.fixture
def credential(credential_text):
    return SecretValue(credential_text)


@pytest.fixture
def placed(credential):
    """Where Change Manager's credential is placed: a made-up source that counts its reads."""
    return source_of(credential)


@pytest.fixture
def instance():
    return MadeUpInstance()


@pytest.fixture
def caller(instance, placed):
    return Caller(INSTANCE, to_the_instance(instance), placed)


def shown_work(work=WORK, version=VERSION):
    """A work at Decide with one proposal version the client may answer, as the read shows it."""
    return ShownWork(
        work=work,
        member=MemberName(client="client-1", name="member-1"),
        entries=(),
        place=None,
        versions=(
            ShownVersion(
                number=1, content=version.content(), fingerprint=fingerprint(version), refusal=None
            ),
        ),
    )


@pytest.fixture
def read_body():
    """A whole record of one work, as the instance's reads give its parts, for a test to change."""
    work = json.loads(json.dumps(work_reply(shown_work())[wire.WORK]))
    return {wire.WORKS: [work], wire.UNREAD: [], wire.ONBOARDINGS: [], wire.EXPOSURES: []}


@pytest.fixture
def work_body(read_body):
    """The 200 body of a read of that one work, for a test to change."""
    [work] = read_body[wire.WORKS]
    return {wire.WORK: work, wire.UNREAD: None, wire.EXPOSURE: None}


def read_work(caller, token, work=WORK):
    """The caller's read of one work, as the client."""
    return caller.read_work(CLIENTS_READS, token, work)


def the_work(caller, token, work=WORK):
    """The work the client's read gives, given whole."""
    given = read_work(caller, token, work).given
    assert isinstance(given, Work)
    return given


def read_page(caller, token, number=1):
    """The caller's read of a page of the works, as the client."""
    return caller.read_page(CLIENTS_READS, token, number)


# The real instance's.


class ToTheApplication:
    """Stands where the HTTPS sender stands, and hands each request to the web application."""

    def __init__(self, application):
        self.client = TestClient(application, base_url=INSTANCE_URL)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        assert url.startswith(f"{INSTANCE_URL}/")
        path = url.removeprefix(INSTANCE_URL)
        response = self.client.request(
            method, path, headers=dict(headers), content=body, follow_redirects=False
        )
        return Reply(response.status_code, response.content)


@pytest.fixture
def record():
    return InMemoryRecord()


@pytest.fixture
def member_record():
    return InMemoryMemberRecord()


@pytest.fixture
def onboardings(member_record):
    """The client's onboardings, on the member record in memory."""
    return Onboardings(PORTFOLIO.client.name, member_record, member_record)


@pytest.fixture
def at_decide(record):
    """Run a work to Decide on the record, with `version` as its proposal version 1."""

    def run(work, version=VERSION):
        flow = Flow()
        flow.work = work
        flow.record = record
        flow.record.add(requested(flow))
        flow.run_to(Stage.PROPOSE)
        flow.record.add(proposed(flow, version=version))
        flow.run_to(Stage.DECIDE)
        return flow

    return run


@pytest.fixture
def waiting_for_acceptance(at_decide):
    """Run asked-for work to Decide, then on until it waits at Verify, with Verify's done line in,
    for the client's acceptance of its round. Nothing accepts it."""

    def run(work, version=VERSION):
        flow = at_decide(work, version)
        assert flow.run().kind is StepKind.WAITING
        assert flow.visits()[-1][0] is Stage.VERIFY
        assert flow.lines()[-1] == (Stage.VERIFY, flow.visits()[-1][1], Outcome.DONE)
        return flow

    return run


@pytest.fixture
def real_caller(record, onboardings, token, credential_text, placed):
    """The caller, over the guard, to the real web application on `record`, with its credential
    read from `placed`, which the instance takes until a test places another value."""
    alerts = AlertSender(
        ALERTS_HOST,
        SecretValue(MADE_UP_TOKEN),
        Outbound(MadeUpAlertHub(), sleep=lambda seconds: None),
        timeout=5.0,
    )
    application = web_application(
        BUILD,
        create_engine(UNUSED_DATABASE),
        alerts,
        ErrorSetup(),
        checker=KnowsOneToken(token),
        wardens_checker=KnowsOneToken(SecretValue(f"made-up-other-{secrets.token_hex(16)}")),
        credential=ChangeManagerCredential([fingerprint_of(credential_text)]),
        record=record,
        members=lambda: PORTFOLIO,
        onboardings=onboardings,
        clock=lambda: max(entry.at for entry in record.kept),
        limits=Flow().limits,
        alerts=lambda: Result("alerts", Answer.PASSED),
        runner=lambda: LOOK,
        heartbeat=lambda: SetUp.SET_UP,
    )
    outbound = to_the_instance(ToTheApplication(application))
    return Caller(INSTANCE, outbound, placed)


@pytest.fixture
def real_caller_checking_logins(record, onboardings, credential_text, login_service):
    """The caller, over the guard, to the real web application on `record`, whose login check is
    the real one, over the made-up login service's published keys: a token that service signs for
    `LOGIN` names that person."""
    alerts = AlertSender(
        ALERTS_HOST,
        SecretValue(MADE_UP_TOKEN),
        Outbound(MadeUpAlertHub(), sleep=lambda seconds: None),
        timeout=5.0,
    )
    checker = LoginTokenChecker(
        issuer=ISSUER,
        keys_address=KEYS_ADDRESS,
        audience=AUDIENCE,
        login=LOGIN,
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=Outbound(
            KeysSender(keys_reply(login_service.published())), sleep=lambda seconds: None
        ),
    )
    application = web_application(
        BUILD,
        create_engine(UNUSED_DATABASE),
        alerts,
        ErrorSetup(),
        checker=checker,
        wardens_checker=KnowsOneToken(SecretValue(f"made-up-other-{secrets.token_hex(16)}")),
        credential=ChangeManagerCredential([fingerprint_of(credential_text)]),
        record=record,
        members=lambda: PORTFOLIO,
        onboardings=onboardings,
        clock=lambda: max(entry.at for entry in record.kept),
        limits=Flow().limits,
        alerts=lambda: Result("alerts", Answer.PASSED),
        runner=lambda: LOOK,
        heartbeat=lambda: SetUp.SET_UP,
    )
    outbound = to_the_instance(ToTheApplication(application))
    return Caller(INSTANCE, outbound, source_of(SecretValue(credential_text)))


# Change Manager's settings.

CHANGE_MANAGER_ADDRESS_VALUE = "https://change-manager.example.test/signed-in/"
AUTHORIZATION_PATH = "/application/o/authorize/"
AUTHORIZATION_ADDRESS = f"https://{LOGIN_HOST}{AUTHORIZATION_PATH}"
TOKEN_PATH = "/application/o/token/"
TOKEN_ADDRESS = f"https://{LOGIN_HOST}{TOKEN_PATH}"


def good_setting_lines():
    """Change Manager's settings as a configuration file says them, each value made up, as TOML."""
    return {
        LOGIN_SERVICE.name: f'"{ISSUER}"',
        PUBLISHED_KEYS.name: f'"{KEYS_ADDRESS}"',
        CHANGE_MANAGER.name: f'"{AUDIENCE}"',
        WARDENS_VIEW.name: f'"{WARDENS_AUDIENCE}"',
        CHANGE_MANAGER_ADDRESS.name: f'"{CHANGE_MANAGER_ADDRESS_VALUE}"',
        LOGIN_SERVICE_AUTHORIZATION.name: f'"{AUTHORIZATION_ADDRESS}"',
        LOGIN_SERVICE_TOKEN.name: f'"{TOKEN_ADDRESS}"',
        INSTANCE_ADDRESS.name: f'"{INSTANCE}"',
    }


@pytest.fixture
def settings_file(tmp_path):
    """A configuration file of the good lines, with `changes` (a value as TOML writes it), and
    without each name in `left_out`. Gives the file's path."""

    def write(left_out=(), **changes):
        lines = {
            name: value
            for name, value in (good_setting_lines() | changes).items()
            if name not in left_out
        }
        path = tmp_path / "change-manager.toml"
        path.write_text("".join(f"{name} = {value}\n" for name, value in lines.items()))
        return path

    return write


# A sign-in, at a made-up login service.


@dataclass
class MadeUpLoginService:
    """Stands where the HTTPS sender stands, as the login service: a GET of its keys address gives
    `keys`, and a POST to its token address gives `token_reply`, or raises it. It keeps each
    request; any other gets a 404, since the guard would turn an error raised here into no
    answer."""

    keys: dict
    token_reply: Reply | Exception = field(default_factory=lambda: Reply(500, b""))
    sent: list[tuple[str, str, dict, bytes | None]] = field(default_factory=list)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append((method, url, dict(headers), body))
        if (method, url) == ("GET", KEYS_ADDRESS):
            return Reply(200, json.dumps(self.keys).encode())
        if (method, url) != ("POST", TOKEN_ADDRESS):
            return Reply(404, b"")
        if isinstance(self.token_reply, Exception):
            raise self.token_reply
        return self.token_reply

    def posts(self):
        return [sent for sent in self.sent if sent[0] == "POST"]

    def asked_only_its_own_addresses(self):
        """Whether every request was a GET of the keys or a POST to the token address."""
        allowed = {("GET", KEYS_ADDRESS), ("POST", TOKEN_ADDRESS)}
        return all((method, url) in allowed for method, url, _headers, _body in self.sent)

    def gives(self, status, body):
        """Give `body`, as JSON unless it's bytes, with `status`, to the token POST."""
        self.token_reply = Reply(status, body if type(body) is bytes else json.dumps(body).encode())

    def gives_token(self, token, **more):
        """A 200 whose body holds `token` as the ID token, with `more` beside it."""
        self.gives(200, {"id_token": token.reveal(), "token_type": "Bearer", **more})


class Clock:
    """A count of seconds a test moves."""

    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def pending(clock):
    return PendingSignIns(clock)


@pytest.fixture
def made_up_login_service(login_service):
    return MadeUpLoginService(login_service.published())


@pytest.fixture
def sign_in(settings_file, made_up_login_service, pending):
    """A sign-in built from the good settings, to the made-up login service."""
    outbound = Outbound(made_up_login_service, sleep=lambda _seconds: None)
    return SignIn(sign_in_parts(read_change_managers_settings(settings_file()), outbound), pending)


def query_of(answer):
    """The start's address's query, by name."""
    return parse_qs(urlsplit(answer.address).query, keep_blank_values=True)


def nonce_of(answer):
    return query_of(answer)["nonce"][0]


# Change Manager's application with a route that fails on purpose.


def failing_change_manager(message):
    """Change Manager's application, with `/boom`, a route that raises `Failing(message)`."""
    application = inert_change_manager(BUILD)

    @application.get("/boom")
    def boom():
        raise Failing(message)

    return application


# Change Manager's application, built from its parts.

CHANGE_MANAGER_BASE = f"https://{urlsplit(CHANGE_MANAGER_ADDRESS_VALUE).netloc}"
CALLBACK_PATH = urlsplit(CHANGE_MANAGER_ADDRESS_VALUE).path


def never_found(method, url, headers, body, timeout, largest_body=None):
    """Stands where the HTTPS sender stands, and gives every request a 404."""
    return Reply(404, b"")


def inert_change_manager(build):
    """Change Manager's application for `build`, from the good settings, with a login service and
    an instance that give every request a 404, and fresh pending sign-ins and sessions."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "change-manager.toml"
        lines = good_setting_lines().items()
        path.write_text("".join(f"{name} = {value}\n" for name, value in lines))
        settings = read_change_managers_settings(path)
    login = Outbound(never_found, sleep=lambda _seconds: None)
    parts = sign_in_parts(settings, login)
    wardens = WardensSignIn(
        wardens_sign_in_parts(settings, login),
        PendingSignIns(time.monotonic),
        Sessions(time.time),
    )
    caller = Caller(
        INSTANCE,
        to_the_instance(never_found),
        source_of(SecretValue(f"made-up-credential-{secrets.token_hex(16)}")),
    )
    return change_manager_application(
        build,
        sign_in_parts=parts,
        pending=PendingSignIns(time.monotonic),
        sessions=Sessions(time.time),
        caller=caller,
        wardens=wardens,
    )


class WallClock:
    """Epoch seconds a test sets, moved on by `step` after each reading."""

    def __init__(self):
        self.now = float(int(time.time()))
        self.step = 0.0

    def __call__(self):
        read = self.now
        self.now += self.step
        return read


@pytest.fixture
def wall_clock():
    return WallClock()


@pytest.fixture
def sessions(wall_clock):
    return Sessions(wall_clock)


@pytest.fixture
def parts(settings_file, made_up_login_service):
    """The sign-in's parts from the good settings, to the made-up login service."""
    outbound = Outbound(made_up_login_service, sleep=lambda _seconds: None)
    return sign_in_parts(read_change_managers_settings(settings_file()), outbound)


class WrongShape:
    """Stands where the outbound guard stands, and refuses every request as one of the wrong
    shape, as the guard does a request this code made wrongly."""

    def send(self, *args, **options):
        raise ValueError("made-up wrong shape")


def client_of(application):
    """A test client on Change Manager's own address, which follows no redirect."""
    return TestClient(application, base_url=CHANGE_MANAGER_BASE, follow_redirects=False)


@pytest.fixture
def wardens_parts(settings_file, made_up_login_service):
    """The Warden's sign-in's parts from the good settings, to the made-up login service."""
    outbound = Outbound(made_up_login_service, sleep=lambda _seconds: None)
    return wardens_sign_in_parts(read_change_managers_settings(settings_file()), outbound)


@pytest.fixture
def wardens_pending(clock):
    return PendingSignIns(clock)


@pytest.fixture
def wardens_sessions(wall_clock):
    return Sessions(wall_clock)


@pytest.fixture
def wardens(wardens_parts, wardens_pending, wardens_sessions):
    """The Warden's sign-in: its parts, its pending sign-ins, and its sessions."""
    return WardensSignIn(wardens_parts, wardens_pending, wardens_sessions)


@pytest.fixture
def change_manager(parts, pending, sessions, caller, wardens):
    """A test client of Change Manager's application, signing in at the made-up login service, and
    calling the made-up instance."""
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
    )


# Change Manager's entry point.


@pytest.fixture(autouse=True)
def logging_as_it_was():
    """`main` configures structlog, and the server's configuration the root logger, on this test's
    stdout; each test leaves both as it found them."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    structlog.reset_defaults()
    root.handlers[:] = handlers
    root.setLevel(level)


BUILT_COMMIT = "c3" * 20


@pytest.fixture
def commit_file(tmp_path):
    """The build's commit, as the image writes it."""
    path = tmp_path / "commit"
    path.write_text(f"{BUILT_COMMIT}\n")
    return path
