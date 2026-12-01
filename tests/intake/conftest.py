"""A client with one member, a fact about it, and a record to store it in.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, taken as it is.
"""

import secrets
from dataclasses import replace

import pytest

from sds.intake.something_happened import ReportedFact
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.record.member_entries import MemberName
from sds.record.samples import MODULE, NOON
from tests.record.conftest import InMemoryMemberRecord, database, server

__all__ = ["database", "server"]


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
