"""A record of its own for each test, since the read lists every work a record holds, and the
client's portfolio: `client-1` with `member-1`, the member that `tests/decide/conftest.py`'s request
names. The flow is `tests/release/conftest.py`'s reading flow, on that record: its footprint reader
gives the member's Release part, an app that doesn't deploy.
"""

from dataclasses import replace

import pytest

from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.postgres_record import PostgresWorkList
from sds.record.read_the_record import read_the_record
from tests.decide.conftest import called, requested, to_decide
from tests.orchestrator.conftest import START, InMemoryRecord
from tests.release.conftest import reading_flow

CLIENT = Client("client-1", "a login")
PORTFOLIO = Portfolio(CLIENT, [Member("member-1", CLIENT)])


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


@pytest.fixture
def work_list(fresh):
    return PostgresWorkList(fresh.engine("running"))


@pytest.fixture
def read(work_list):
    """The client's works, as the read gives them out."""
    return lambda members=PORTFOLIO: read_the_record(work_list, members)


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


def requested_by_another(flow, client="client-2", member="member-1"):
    """The work's first entry names a member that isn't in `PORTFOLIO`."""
    flow.record.add(replace(requested(flow), client=client, member=member))
    return flow
