"""A record of its own for each test, since a page lists every work a record holds, and the
client's portfolio: `client-1` with `member-1`, the member that `tests/decide/conftest.py`'s request
names. The flow is `tests/release/conftest.py`'s reading flow, on that record: its footprint reader
gives the member's Release part, an app that doesn't deploy.
"""

from dataclasses import replace
from types import MappingProxyType

import pytest

from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.postgres_record import PostgresRecord
from sds.record.read_the_record import RecordPage, read_a_page, read_one_work
from sds.record.work_pages import PostgresWorkPages, WaitsFor
from tests.decide.conftest import called, requested, to_decide
from tests.orchestrator.conftest import START, InMemoryRecord
from tests.release.conftest import reading_flow

CLIENT = Client("client-1", "a login")
PORTFOLIO = Portfolio(CLIENT, [Member("member-1", CLIENT)])
EVERYONE = frozenset(WaitsFor)


class RecordInPages(PostgresRecord):
    """The record on PostgreSQL, which also gives its works by the page, on one engine."""

    def __init__(self, engine):
        super().__init__(engine)
        self.pages = PostgresWorkPages(engine)

    def page(self, number, people, arrived_before=MappingProxyType({})):
        return self.pages.page(number, people, arrived_before)


@pytest.fixture
def fresh(new_database):
    """A record that no other test adds to."""
    return new_database().in_service()


@pytest.fixture
def record(fresh):
    return fresh.record()


class AlsoOnPostgres(InMemoryRecord):
    """The in-memory record the flow reads, which adds each entry it keeps to `record` too."""

    def __init__(self, record):
        super().__init__()
        self.record = record

    def keep(self, entry):
        super().keep(entry)
        self.record.add(entry)


@pytest.fixture
def make_flow(record):
    """A flow for the work named, starting at `start`, on the test's record."""

    def make(work, start=START):
        flow = reading_flow()
        flow.work = work
        flow.start = start
        flow.now = start
        flow.record = AlsoOnPostgres(record)
        return flow

    return make


def a_page(record, number=1, people=EVERYONE, members=PORTFOLIO, limits=None):
    """A page of the client's works, which the record gives."""
    page = read_a_page(record, members, number, people, limits)
    assert isinstance(page, RecordPage)
    return page


@pytest.fixture
def pages(fresh):
    return RecordInPages(fresh.engine("running"))


@pytest.fixture
def read_page(pages):
    """A page of the client's works."""

    def read(number=1, members=PORTFOLIO, people=EVERYONE):
        return read_a_page(pages, members, number, people)

    return read


@pytest.fixture
def read(pages, read_page):
    """Each work the first page lists, whole, as the read of that work alone gives it, then each it
    gives as unread; or what the page's read or a work's gave when it's unread."""

    def read(members=PORTFOLIO):
        page = read_page(members=members)
        if isinstance(page, Unread):
            return page
        names = [work.work for work in (*page.works, *page.unread)]
        return tuple(read_one_work(pages, members, name) for name in names)

    return read


def asked_for(flow):
    """The work, asked for, stands at Decide with proposal version 1 stored."""
    return to_decide(flow)


def something_happened(flow, asked=False):
    """The work came in because something happened, and stands at Decide. `asked`: Decide's call
    to the client is in the record."""
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "intake was done", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
    )
    to_decide(flow)
    if asked:
        flow.record.add(called(flow))
    return flow


THEIR_WORDS = "Add a page that only another client asked for."


def requested_by_another(flow, client="client-2", member="member-1"):
    """The work's first entry names a member that isn't in `PORTFOLIO`."""
    asked = replace(requested(flow), client=client, member=member, text=THEIR_WORDS)
    flow.record.add(asked)
    return flow
