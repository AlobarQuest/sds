"""The client's paths under test: a work at Decide on the PostgreSQL record, a login checker that
knows one token, Change Manager's credential, the client's members, and a way to post to each path.

The work is run to Decide in memory with `tests/decide/conftest.py`'s helpers, then copied to the
record's PostgreSQL database, as `tests/decide/test_with_the_login_checker.py` does. Every secret
here is made when the tests run, and no file holds one.

The page's read lists every work its record holds, so its tests read a database of their own,
through a record that adds and gives pages on one engine, with `tests/record/reading/conftest.py`'s
client.
"""

import secrets
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.web.application import web_application
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.decide.conftest import KnowsOneToken, to_decide
from tests.instance.web.conftest import BUILD
from tests.orchestrator.conftest import Flow
from tests.record.reading.conftest import PORTFOLIO, AlsoOnPostgres, RecordInPages
from tests.release.conftest import reading_flow

CREDENTIAL_HEADER = "X-Change-Manager-Credential"
MEMBER = "member-1"


class Counts(KnowsOneToken):
    """Knows one token, and keeps each token it's asked about."""

    def __init__(self, token):
        super().__init__(token)
        self.asked = []

    def check(self, token):
        self.asked.append(token)
        return super().check(token)


class CantCheck:
    def check(self, _token):
        return TokenAnswer(Checked.COULDNT_CHECK, reason="the made-up keys couldn't be fetched")


class WatchesTheBody:
    """Plain ASGI around the application: counts each time anything asks for the request's body."""

    def __init__(self, app):
        self.app = app
        self.reads = 0

    async def __call__(self, scope, receive, send):
        async def watched():
            self.reads += 1
            return await receive()

        await self.app(scope, watched if scope["type"] == "http" else receive, send)


@pytest.fixture
def flow():
    flow = Flow()
    flow.work = f"work-{secrets.token_hex(6)}"
    return flow


@pytest.fixture
def record(database):
    return database.record()


@pytest.fixture
def at_decide(flow, record):
    """The work, run in memory to Decide, with its entries copied to PostgreSQL in their order."""
    to_decide(flow)
    for entry in flow.record.kept:
        record.add(entry)
    return flow


@pytest.fixture
def token():
    return SecretValue(f"made-up-token-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return Counts(token)


@pytest.fixture
def old_credential_text():
    """The credential before a change, listed beside the new one."""
    return f"made-up-old-credential-{secrets.token_hex(16)}"


@pytest.fixture
def credential(credential_text, old_credential_text):
    return ChangeManagerCredential(
        [fingerprint_of(credential_text), fingerprint_of(old_credential_text)]
    )


@pytest.fixture
def portfolio():
    """The client's members, read whole. The client's name is new in each test."""
    client = Client(name=f"client-{secrets.token_hex(6)}", identification="a passkey")
    return Portfolio(client, [Member(name=MEMBER, client=client)])


@pytest.fixture
def members(portfolio):
    return lambda: portfolio


@pytest.fixture
def clock(flow):
    return lambda: flow.now


@pytest.fixture
def watched(application):
    return WatchesTheBody(application)


@pytest.fixture
def client(watched):
    return TestClient(watched)


@pytest.fixture
def headers(credential_text, token):
    """Both secrets in their headers, with any changed: a value of None leaves the header out."""

    def made(credential=credential_text, authorization=f"Bearer {token.reveal()}"):
        given = {CREDENTIAL_HEADER: credential, "Authorization": authorization}
        return {name: value for name, value in given.items() if value is not None}

    return made


@pytest.fixture
def answer_body(flow):
    """An approval of the flow's version 1, with any field changed."""
    body = {
        "work": flow.work,
        "number": 1,
        "fingerprint": str(fingerprint(VERSION)),
        "answer": "approve",
    }
    return lambda **changes: body | changes


@pytest.fixture
def request_body():
    """A request about the client's one member, with its own new name and any field changed."""
    body = {
        "name": f"request-{secrets.token_hex(6)}",
        "text": "Add a page that lists the open invoices.",
        "member": MEMBER,
    }
    return lambda **changes: body | changes


@pytest.fixture
def post(client, headers):
    """Post to a path: JSON, or the bytes given as `content`, with the headers given."""

    def posted(path, body=None, *, content=None, sent_headers=None):
        sent = headers() if sent_headers is None else sent_headers
        if content is not None:
            return client.post(path, content=content, headers=sent)
        return client.post(path, json=body, headers=sent)

    return posted


@pytest.fixture
def application_with(sender, error_setup, unused_engine, path_inputs):
    """A client for an application with any of the paths' inputs changed."""

    def client_for(**changes):
        inputs = path_inputs | changes
        return TestClient(web_application(BUILD, unused_engine, sender, error_setup, **inputs))

    return client_for


# The reads'.

# Each of the client's reads, asked for as Change Manager asks.
A_PAGE = "/record?page=1"
ONE_WORK = "/record/work?work=work-a"
ONE_ONBOARDING = "/record/onboarding?member=member-1"
PARTS = "/record/parts"
EACH_READ = (A_PAGE, ONE_WORK, ONE_ONBOARDING, PARTS)


class CountsCalls:
    """Members, or a record, that count each call before they answer it."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.answers

    def page(self, number, people, arrived_before):
        self.calls += 1
        return self.answers.page(number, people, arrived_before)

    def entries(self, work):
        self.calls += 1
        return self.answers.entries(work)

    def add(self, entry):
        self.calls += 1
        return self.answers.add(entry)


@pytest.fixture
def fresh(new_database):
    """A database that no other test adds to."""
    return new_database().in_service()


@pytest.fixture
def readable(fresh):
    return RecordInPages(fresh.engine("running"))


@pytest.fixture
def make_flow(readable):
    """A flow for the work named, on the read route's record, with a footprint reader that gives the
    member's Release part, an app that doesn't deploy."""

    def make(work):
        flow = reading_flow()
        flow.work = work
        flow.record = AlsoOnPostgres(readable)
        return flow

    return make


@pytest.fixture
def read(application_with, readable, headers):
    """Get the first page, or another read's `path`, with the headers given, from an application
    with any input changed. The record is the test's own and the members are `PORTFOLIO`, unless
    changed."""

    def get(sent_headers=None, *, path=A_PAGE, **changes):
        inputs = {"record": readable, "members": lambda: PORTFOLIO} | changes
        sent = headers() if sent_headers is None else sent_headers
        return application_with(**inputs).get(path, headers=sent)

    return get


@pytest.fixture
def read_one(read):
    """One work, whole, as the read of that work alone gives it."""

    def get(work="work-a", **changes):
        response = read(path=f"/record/work?{urlencode({'work': work})}", **changes)
        assert response.status_code == 200
        assert (response.json()["unread"], response.json()["exposure"]) == (None, None)
        return response.json()["work"]

    return get
