"""A member's record on PostgreSQL, one for each test, with changes to its directives, version
limits, and house rules, and a row that this code can't read. Every name and value is made up.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, taken as it is.
"""

from datetime import timedelta

import pytest
from sqlalchemy import text

from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.record.member_entries import MemberName
from sds.record.member_parts import DirectiveChanged, HouseRuleSwitched, VersionLimitChanged
from sds.record.postgres_record import PostgresMemberList
from sds.record.samples import CLIENT as A_PERSON_AT_THE_CLIENT
from sds.record.samples import NOON, WARDEN, approval_of, onboarded
from tests.members_and_directives.on_the_record.conftest import never_deployed
from tests.orchestrator.propose.fact.conftest import CLIENT, MEMBER, NAME, THE_MEMBER
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server"]

THE_NAME = MemberName(client=CLIENT, name=MEMBER)
A_NEWER_RELEASES_ROW = text(
    "INSERT INTO record.member_entries"
    " (client, member, kind, name, by_kind, by_name, at, zone, body)"
    " SELECT client, member, 'KindOfANewerRelease', name, by_kind, by_name, at, zone, body"
    " FROM record.member_entries WHERE client = :client AND member = :member LIMIT 1"
)


def directive(number, on, member=THE_NAME):
    return DirectiveChanged(
        member=member,
        kind=WITHIN_ITS_MAJOR_VERSION.name,
        number=number,
        on=on,
        by=A_PERSON_AT_THE_CLIENT,
        at=NOON,
    )


def limit(number, below, dependency=NAME, member=THE_NAME):
    return VersionLimitChanged(
        member=member,
        dependency=dependency,
        number=number,
        below=below,
        by=A_PERSON_AT_THE_CLIENT,
        at=NOON,
    )


def switch(rule, number, on, member=THE_NAME):
    """Each is dated a day before the one it follows, so its time never says which is newest."""
    return HouseRuleSwitched(
        member=member,
        rule=rule,
        number=number,
        on=on,
        reason="the Warden and the client agreed it",
        by=WARDEN,
        at=NOON - timedelta(days=number),
    )


@pytest.fixture
def database(new_database):
    return new_database().in_service()


def onboard(record, member):
    entry = onboarded(member)
    for each in (*approval_of(entry), entry):
        record.add(each)


@pytest.fixture
def record(database):
    """The member's record, which holds its onboarding."""
    record = database.member_record()
    onboard(record, THE_NAME)
    return record


@pytest.fixture
def reads_of(database, record):
    """The readers of a client's members, over the record."""
    listed = PostgresMemberList(database.engine("running"))
    return lambda client: MembersOnTheRecord(record, listed, client, never_deployed)


@pytest.fixture
def reads(reads_of):
    return reads_of(THE_MEMBER.client)


@pytest.fixture
def cant_be_read(database, record):
    """Adds a row of a kind this code doesn't know, so no read of the member's record is whole."""

    def add():
        with database.engine("running").begin() as connection:
            connection.execute(A_NEWER_RELEASES_ROW, {"client": CLIENT, "member": MEMBER})

    return add
