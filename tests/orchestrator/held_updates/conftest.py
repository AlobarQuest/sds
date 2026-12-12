"""Works built by hand, entry by entry, for the read of a member's standing held updates, and a work
list to read them from: in memory, or on PostgreSQL, in a database of the test's own, since the read
lists every work a record holds.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, taken as it is. The dependency's
name and versions are made up.
"""

import secrets
from dataclasses import replace

import pytest

from sds.orchestrator.entries import (
    Cancelled,
    Closed,
    Happened,
    Held,
    Lifted,
    Proposed,
    Requested,
)
from sds.orchestrator.stages import Stage
from sds.propose.dependency import Dependency
from sds.record.member_entries import MemberName
from sds.record.postgres_record import PostgresWorkList
from sds.record.samples import (
    CLIENT,
    INSTANCE,
    MODULE,
    NOON,
    REVERT,
    VERSION_WITH_A_DEPENDENCY,
    VERSION_WITH_A_KIND,
    WARDEN,
)
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import insert, new_database, server

__all__ = ["insert", "new_database", "server"]

MEMBER = MemberName(client="client-1", name="member-1")
ANOTHER_MEMBER = MemberName(client="client-1", name="member-2")
DEPENDENCY = Dependency(name="dep-qx47", old="3.1.4-qx", new="4.0.0-qx")
ANOTHER_DEPENDENCY = Dependency(name="dep-wv93", old="1.2.3-wv", new="2.0.0-wv")


def a_work():
    return f"work-{secrets.token_hex(6)}"


def requested(work, member=MEMBER):
    return Requested(
        work=work,
        stage=Stage.INTAKE,
        round=1,
        by=CLIENT,
        at=NOON,
        text="update a dependency",
        client=member.client,
        member=member.name,
    )


def happened(work, member=MEMBER):
    return Happened(
        work=work,
        stage=Stage.INTAKE,
        round=1,
        by=MODULE,
        at=NOON,
        client=member.client,
        member=member.name,
        fact="a-fact",
        kind="kind-made-up",
    )


def proposed(work, number=1, dependency: Dependency | None = DEPENDENCY):
    version = (
        VERSION_WITH_A_KIND
        if dependency is None
        else replace(VERSION_WITH_A_DEPENDENCY, dependency=dependency)
    )
    return Proposed(
        work=work, stage=Stage.PROPOSE, round=1, by=MODULE, at=NOON, number=number, version=version
    )


def held(work, round=1):
    return Held(
        work=work, stage=Stage.WATCH_AND_REPORT, round=round, by=INSTANCE, at=NOON, commit=REVERT
    )


def lifted(work, round=1):
    return Lifted(work=work, stage=Stage.WATCH_AND_REPORT, round=round, by=WARDEN, at=NOON)


def closed(work, round=1):
    return Closed(
        work=work,
        stage=Stage.WATCH_AND_REPORT,
        round=round,
        by=WARDEN,
        at=NOON,
        account="Watch and report was done",
    )


def cancelled(work):
    return Cancelled(work=work, stage=Stage.MAKE, round=1, by=CLIENT, at=NOON, account="made")


def held_update_work(work, member=MEMBER, dependency=DEPENDENCY):
    """A dependency update, asked for, proposed, and held at Watch and report in round 1."""
    return (requested(work, member), proposed(work, dependency=dependency), held(work))


class InMemoryWorkList(InMemoryRecord):
    """The in-memory record, which also lists every work it holds, as `PostgresWorkList` does."""

    def works(self):
        return tuple(dict.fromkeys(entry.work for entry in self.kept))


class OnPostgres:
    """A record on PostgreSQL that adds, and lists every work through `PostgresWorkList`."""

    def __init__(self, database):
        self.database = database
        self.record = database.record()
        self.listed = PostgresWorkList(database.engine("running"))

    def add(self, entry):
        self.record.add(entry)

    def works(self):
        return self.listed.works()

    def entries(self, work):
        return self.listed.entries(work)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def work_list(request):
    """A work list that holds only what the test adds."""
    if request.param == "in memory":
        return InMemoryWorkList()
    return OnPostgres(request.getfixturevalue("new_database")().in_service())


@pytest.fixture
def postgres(new_database):
    """A work list on PostgreSQL that holds only what the test adds."""
    return OnPostgres(new_database().in_service())


def add_all(work_list, *entries):
    for entry in entries:
        work_list.add(entry)
