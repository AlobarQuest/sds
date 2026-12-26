"""The Warden's reads under test, `GET /warden/record` and the paths under it, on an in-memory
record that counts each time it's read.

Each login checker knows one token: the Warden's names the Warden, and the client's names a person
at the client. Each keeps every token it's asked about, so a test can say which checker saw which
token. The client's members are `tests/record/reading/conftest.py`'s `PORTFOLIO`, whose member the
works below name. Change Manager's credential, the application, and its test client are
`tests/instance/web/conftest.py`'s. Every secret here is made when the tests run, and no file holds
one.
"""

import secrets
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.application import web_application
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.stages import Stage
from tests.decide.conftest import proposed, requested
from tests.instance.web.conftest import BUILD
from tests.orchestrator.conftest import START, Flow, InMemoryRecord
from tests.record.reading.conftest import PORTFOLIO

WARDENS_RECORD = "/warden/record"
A_PAGE = f"{WARDENS_RECORD}?page=1"
ONE_WORK = f"{WARDENS_RECORD}/work?work=work-a"
ONE_ONBOARDING = f"{WARDENS_RECORD}/onboarding?member=member-1"
PARTS = "/warden/record/parts"
EACH_READ = (A_PAGE, ONE_WORK, ONE_ONBOARDING, PARTS)
CREDENTIAL_HEADER = "X-Change-Manager-Credential"
THE_WARDEN = Actor(ActorKind.WARDEN, "made-up-warden")
THE_CLIENTS_PERSON = Actor(ActorKind.PERSON_AT_THE_CLIENT, "made-up-person-at-the-client")
LOGIN_REFUSED = {"taken": "refused", "refusal": "LOGIN_REFUSED"}
COULDNT_CHECK = {"taken": "couldn't check"}


class Counts:
    """Names `who` for its one token, refuses any other, and keeps each token it's asked about."""

    def __init__(self, token, who):
        self.token = token
        self.who = who
        self.asked = []

    def check(self, token):
        self.asked.append(token)
        if token == self.token:
            return TokenAnswer(Checked.WHO_IT_IS, actor=self.who)
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


class CountsItsReads(InMemoryRecord):
    """The in-memory record, which counts each page and each work read from it."""

    def __init__(self):
        super().__init__()
        self.reads = 0

    def page(self, number, people, arrived_before):
        self.reads += 1
        return super().page(number, people, arrived_before)

    def entries(self, work):
        self.reads += 1
        return super().entries(work)


@pytest.fixture
def wardens_token():
    return SecretValue(f"made-up-wardens-token-{secrets.token_hex(16)}")


@pytest.fixture
def token():
    """The client's token."""
    return SecretValue(f"made-up-clients-token-{secrets.token_hex(16)}")


@pytest.fixture
def wardens_checker(wardens_token):
    return Counts(wardens_token, THE_WARDEN)


@pytest.fixture
def checker(token):
    return Counts(token, THE_CLIENTS_PERSON)


@pytest.fixture
def record():
    return CountsItsReads()


@pytest.fixture
def clock():
    """Within every stage's limit of the work the tests run."""
    return lambda: START + timedelta(minutes=30)


@pytest.fixture
def members():
    return lambda: PORTFOLIO


@pytest.fixture
def at_decide(record):
    """Run the work named to Decide on the record, with one proposal version."""

    def run(work):
        flow = Flow()
        flow.work = work
        flow.record = record
        flow.record.add(requested(flow))
        flow.run_to(Stage.PROPOSE)
        flow.record.add(proposed(flow))
        flow.run_to(Stage.DECIDE)
        return flow

    return run


@pytest.fixture
def headers(credential_text, wardens_token):
    """Both secrets in their headers, the Warden's token unless another is given; a value of None
    leaves the header out."""

    def made(credential=credential_text, token=wardens_token):
        given = {
            CREDENTIAL_HEADER: credential,
            "Authorization": None if token is None else f"Bearer {token.reveal()}",
        }
        return {name: value for name, value in given.items() if value is not None}

    return made


@pytest.fixture
def read(client, headers):
    """Get a path, the Warden's first page unless another is given, with the headers given."""

    def get(path=A_PAGE, sent_headers=None):
        return client.get(path, headers=headers() if sent_headers is None else sent_headers)

    return get


@pytest.fixture
def application_with(sender, error_setup, unused_engine, path_inputs):
    """A test client for an application with any of the paths' inputs changed."""

    def client_for(**changes):
        inputs = path_inputs | changes
        return TestClient(web_application(BUILD, unused_engine, sender, error_setup, **inputs))

    return client_for
