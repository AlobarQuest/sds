"""The entry that says whose a work is, read alone, so another entry that can't be read doesn't hide
it; and `read_work`, which tells one unreadable work from a record that doesn't answer."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Happened, Requested, SecretToRotate
from sds.orchestrator.exposures import exposure_work
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.postgres_record import PostgresWorkList
from sds.record.record_backups import record_backups_work
from sds.record.samples import every_kind
from sds.record.work_list import MOST_NAMED, UnreadWork, read_work, unread_reason
from sds.record.works_deleted import works_deleted_work

MEMBER = MemberName("client-1", "member-1")


@pytest.fixture
def database(new_database):
    return new_database().in_service()


@pytest.fixture
def works(database):
    return PostgresWorkList(database.engine("running"))


@pytest.fixture
def unreadable(database, insert):
    """Adds an entry that can't be read to the work, as no operational function can."""

    def add(work, **row):
        with database.engine("owner").begin() as connection:
            insert(connection, work, **{"kind": "NotAKind", **row})

    return add


def opens(kind, work="work-a"):
    return replace(next(each for each in every_kind(work) if type(each) is kind), work=work)


@pytest.mark.parametrize("kind", [Requested, Happened, SecretToRotate])
def test_the_opening_is_read_beside_an_entry_that_cant_be(database, works, unreadable, kind):
    opening = opens(kind)
    database.record().add(opening)
    unreadable("work-a")

    assert works.opening("work-a") == opening
    read = read_work(works, "work-a")
    assert isinstance(read, UnreadWork)
    assert not read.is_anyones
    names_a_member = isinstance(opening, Requested | Happened)
    assert read.member == (MemberName(opening.client, opening.member) if names_a_member else None)


def test_an_opening_that_cant_be_read_or_isnt_there_is_anyones(works, unreadable):
    unreadable("work-a", kind="Happened")
    unreadable("work-b")

    with pytest.raises(UnreadableEntryError):
        works.opening("work-a")
    assert works.opening("work-b") is None
    for work in ("work-a", "work-b"):
        read = read_work(works, work)
        assert isinstance(read, UnreadWork)
        assert (read.member, read.is_anyones, read.may_be_of(MEMBER)) == (None, True, True)


@pytest.mark.parametrize(
    "work",
    [
        record_backups_work("client-1"),
        works_deleted_work("client-1"),
        exposure_work("client-1", "a fact"),
    ],
)
def test_the_records_own_and_an_exposures_notice_are_no_members(works, unreadable, work):
    unreadable(work)

    read = read_work(works, work)
    assert isinstance(read, UnreadWork)
    assert not read.may_be_of(MEMBER)


def test_a_record_that_doesnt_answer_isnt_one_unreadable_work():
    class NoAnswer:
        def works(self):
            return ("work-a",)

        def entries(self, work):
            raise ConnectionError("made-up")

        def opening(self, work):
            raise ConnectionError("made-up")

    with pytest.raises(ConnectionError):
        read_work(NoAnswer(), "work-a")


def test_the_reason_names_the_first_works_and_counts_the_rest():
    unread = [
        UnreadWork(work, UnreadableEntryError("zz-row"), opens(Happened, work))
        for work in (f"work-{number}" for number in range(MOST_NAMED + 2))
    ]
    assert unread_reason(unread) == (
        "the record can't be read of work-0, work-1, work-2, and 2 more"
    )
