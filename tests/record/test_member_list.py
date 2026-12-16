"""The member list: each of a client's members the record holds an entry about, once, by name."""

import secrets

import pytest

from sds.record.member_entries import MemberName
from sds.record.samples import about_member, reported_about
from tests.record.conftest import InMemoryMemberRecord


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryMemberRecord()
    return request.getfixturevalue("member_record")


@pytest.fixture
def client():
    """A client that no other test names: the record's rows outlive each test."""
    return f"client-{secrets.token_hex(6)}"


def test_a_client_with_no_entries_has_no_members(either, client):
    assert either.members(client) == ()


def test_each_member_with_an_entry_is_listed_once_in_order(either, client):
    for name in ("member-b", "member-a"):
        for entry in about_member(MemberName(client=client, name=name)):
            either.add(entry)
    assert either.members(client) == (
        MemberName(client=client, name="member-a"),
        MemberName(client=client, name="member-b"),
    )


def test_another_clients_member_isnt_listed(either, client):
    either.add(reported_about(MemberName(client=f"{client}-other", name="member-a"))[0])
    assert either.members(client) == ()
