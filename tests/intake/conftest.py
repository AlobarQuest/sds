"""A client with one member, a fact about it, and a record to store it in. A request, a login
token checker, and a work's record to store the request in.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, and the made-up login service is
`tests/identity_and_secrets/conftest.py`'s, each taken as it is.
"""

import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.intake.add_a_request import Request
from sds.intake.conformance import CHANGES, FACT, FACTS
from sds.intake.something_happened import ReportedFact, something_happened
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.samples import MODULE, NOON
from tests.identity_and_secrets.conftest import (
    LOGIN,
    checker,
    keys_sender,
    login_service,
    outbound,
)
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord, database, server

__all__ = ["checker", "database", "keys_sender", "login_service", "outbound", "server"]
WHO_ASKED = Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)


def happened(
    record, members, reported, works=None, facts: object = FACTS, changes: object = CHANGES
):
    """The door, on a work's record of its own unless `works` is given, with the made-up kinds that
    `sds.intake.conformance` declares unless others are given."""
    works = InMemoryRecord() if works is None else works
    return something_happened(record, works, members, facts, changes, reported)


@pytest.fixture
def client():
    """A client that no other test names."""
    return Client(name=f"client-{secrets.token_hex(6)}", identification="a passkey")


@pytest.fixture
def member(client):
    return Member(name="member-1", client=client)


@pytest.fixture
def portfolio(client, member):
    """The client's members, read whole."""
    return Portfolio(client, [member, Member(name="member-2", client=client)])


@pytest.fixture
def in_memory():
    return InMemoryMemberRecord()


@pytest.fixture
def postgres(database):
    return database.member_record()


@pytest.fixture
def reported(member):
    """A fact about the member, with any of its fields changed."""
    fact = ReportedFact(
        member=MemberName.of(member),
        fact="backup 2026-01-01",
        happened="a backup ran",
        by=MODULE,
        at=NOON,
    )
    return lambda **changes: replace(fact, **changes)


@pytest.fixture
def of_a_kind(reported):
    """A fact of the made-up kind, by a module, whose rule gives the made-up kind of change; with
    any of its fields changed."""
    fact = reported(
        fact="dependency update 8",
        kind=FACT.name,
        values=(("to", "2.0"), ("from", "1.9")),
    )
    return lambda **changes: replace(fact, **changes)


class Spy(InMemoryMemberRecord):
    """Counts each call, so that a test can show that what was refused never reached the record."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def entries(self, member):
        self.calls.append("entries")
        return super().entries(member)

    def add(self, entry):
        self.calls.append("add")
        super().add(entry)


@pytest.fixture
def spy():
    return Spy()


@pytest.fixture
def work_record():
    return InMemoryRecord()


@pytest.fixture
def postgres_work_record(database):
    return database.record()


@pytest.fixture
def request_named():
    """A request's own name that no other test gives."""
    return f"request-{secrets.token_hex(6)}"


@pytest.fixture
def asked(login_service, request_named, member):
    """A request about the client's member as it arrives, with a token the checker accepts, and
    with any field changed."""
    request = Request(
        name=request_named,
        text="Add a page that lists this month's bookings.",
        member=member.name,
        token=login_service.token(),
        at=NOON,
    )
    return lambda **changes: replace(request, **changes)


@pytest.fixture
def unchecked(keys_sender):
    """The login service's keys can't be fetched, so no token can be checked."""
    keys_sender.reply = Reply(500, b"{}")


class WorkSpy(InMemoryRecord):
    """Counts each call, so that a test can show that what was refused never reached the record."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def entries(self, work):
        self.calls.append("entries")
        return super().entries(work)

    def add(self, entry):
        self.calls.append("add")
        super().add(entry)


@pytest.fixture
def work_spy():
    return WorkSpy()
