"""A client's member record in memory, a record that can't be read, and the readers over them.
Every name and value here is made up."""

from dataclasses import replace

import pytest

from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.members_and_directives.people import Client
from sds.record.member_entries import MemberName
from sds.record.samples import approval_of, onboarded, reported_about
from tests.record.conftest import InMemoryMemberRecord

CLIENT = Client("client-a", "the instance's settings")
MEMBER = MemberName(client="client-a", name="app-a")


def never_deployed(member, app):
    """Release hasn't deployed the member's app."""
    return False


class UnreadableRecord(InMemoryMemberRecord):
    """A record whose rows can't be read: each read raises, with a row's text in its message."""

    def __init__(self, *, lists=True):
        super().__init__()
        self.lists = lists

    def entries(self, member):
        raise LookupError("a row held made-up-row-text")

    def members(self, client):
        if self.lists:
            return (MEMBER,)
        raise OSError("the server sent made-up-row-text")


@pytest.fixture
def record():
    return InMemoryMemberRecord()


@pytest.fixture
def onboard(record):
    """Onboarding's entry for `MEMBER`, or for a member named `name`, added to the record."""

    def add(name=MEMBER.name, **changed):
        member = MemberName(client=CLIENT.name, name=name)
        entry = replace(onboarded(member), **changed)
        for each in (*approval_of(entry), entry):
            record.add(each)
        return member

    return add


@pytest.fixture
def reads(record):
    return MembersOnTheRecord(record, record, CLIENT, never_deployed)


@pytest.fixture
def a_fact(record):
    """A fact about a member, with no onboarding entry."""
    member = MemberName(client=CLIENT.name, name="app-with-a-fact-only")
    record.add(reported_about(member)[0])
    return member
