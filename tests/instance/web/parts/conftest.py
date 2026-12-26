"""A client's directives and version limits on the instance's paths: the reads that show them, to
the client and to the Warden, and the changes the client sends on `POST /answers`.

The member's record is in memory, and holds the onboarding of the client's one member. Each login
checker knows one token: the client's names a person at the client, and the Warden's the Warden.
Every name and value is made up, and every secret is made when the tests run.
"""

import secrets

import pytest
from fastapi.testclient import TestClient

from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.application import web_application
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.member_parts import Change, HouseRuleSwitched
from sds.record.onboardings import Onboardings
from tests.instance.web.conftest import BUILD
from tests.instance.web.wardens_read.conftest import Counts
from tests.members_and_directives.changes_in_force.conftest import onboard
from tests.record.conftest import InMemoryMemberRecord

CREDENTIAL_HEADER = "X-Change-Manager-Credential"
THE_CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "made-up-person-at-the-client")
THE_WARDEN = Actor(ActorKind.WARDEN, "made-up-warden")
MEMBER = MemberName(client="client-made-up", name="member-1")
OTHER = MemberName(client="client-made-up", name="member-2")
KIND = WITHIN_ITS_MAJOR_VERSION.name
DEPENDENCY = "dep-zq31"
STORED = (200, {"taken": "stored"})


def refused(refusal):
    return (400, {"taken": "refused", "refusal": refusal})


def answered(response):
    return (response.status_code, response.json())


class Record(InMemoryMemberRecord):
    """The member's record in memory. A read of a member in `unread` raises, and `meanwhile`, when
    a test sets it, runs once between a path's read and its add."""

    def __init__(self):
        super().__init__()
        self.unread = set()
        self.meanwhile = None

    def entries(self, member):
        if member in self.unread:
            raise LookupError("zz-a-rows-text")
        return super().entries(member)

    def add(self, entry):
        then, self.meanwhile = self.meanwhile, None
        if then is not None:
            then()
        super().add(entry)

    def changes(self):
        return [entry for entry in self.kept if isinstance(entry, Change)]

    def switches(self):
        return [entry for entry in self.kept if isinstance(entry, HouseRuleSwitched)]


@pytest.fixture
def member_record():
    record = Record()
    onboard(record, MEMBER)
    return record


@pytest.fixture
def onboardings(member_record):
    return Onboardings(MEMBER.client, member_record, member_record)


@pytest.fixture
def token():
    return SecretValue(f"made-up-clients-token-{secrets.token_hex(16)}")


@pytest.fixture
def wardens_token():
    return SecretValue(f"made-up-wardens-token-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return Counts(token, THE_CLIENT)


@pytest.fixture
def wardens_checker(wardens_token):
    return Counts(wardens_token, THE_WARDEN)


@pytest.fixture
def headers(credential_text):
    def of(token):
        return {
            CREDENTIAL_HEADER: credential_text,
            "Authorization": f"Bearer {token.reveal()}",
        }

    return of


@pytest.fixture
def send(client, headers, token):
    """Post a change to `/answers`, as the client unless another's token is given."""

    def sent(body, sent_token=token):
        return answered(client.post("/answers", json=body, headers=headers(sent_token)))

    return sent


@pytest.fixture
def parts(client, headers, token):
    """What the client's read shows of each member, by its name."""

    def read():
        response = client.get("/record/parts", headers=headers(token))
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        return {each["member"]: each["parts"] for each in response.json()["members"]}

    return read


def directive(answer="set", changes=0, **others):
    return {
        "member": MEMBER.name,
        "directive": KIND,
        "answer": answer,
        "changes": changes,
    } | others


def limit(below: str | None = "8.0.0", changes=0, **others):
    """The version limit set, or, with no version, removed."""
    body = {
        "member": MEMBER.name,
        "version_limit": DEPENDENCY,
        "answer": "remove" if below is None else "set",
        "changes": changes,
    }
    return body | ({} if below is None else {"below": below}) | others


def switched(on=False, changes=0, **others):
    """The Warden's switch of house rule 4 for the member, off unless `on`."""
    return {
        "member": MEMBER.name,
        "house_rule": 4,
        "on": on,
        "reason": "the app is down by design",
        "changes": changes,
    } | others


@pytest.fixture
def send_switch(client, headers, wardens_token):
    """Post a switch to `/switches`, as the Warden unless another's token is given."""

    def sent(body, sent_token=wardens_token):
        return answered(client.post("/switches", json=body, headers=headers(sent_token)))

    return sent


@pytest.fixture
def client_for(sender, error_setup, unused_engine, path_inputs):
    """A client for an application with any of the paths' inputs changed."""

    def of(**changes):
        inputs = path_inputs | changes
        return TestClient(web_application(BUILD, unused_engine, sender, error_setup, **inputs))

    return of
