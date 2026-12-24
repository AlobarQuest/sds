"""The runner over a PostgreSQL record holding many works, which it keeps in memory as an instance's
does, with what PostgreSQL read of its entries, and which works were read whole."""

import pytest

from sds.instance.outside import PostgresRecordOfWork
from sds.instance.runner import Runner
from sds.instance.wiring import wire
from sds.orchestrator.entries import Happened
from sds.record import works_in_memory
from tests.change_manager.many_works.conftest import entries_read
from tests.instance.run.conftest import CREDENTIAL, changed
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord, insert, new_database, server
from tests.record.pages.conftest import finished_work, put_in, renamed
from tests.record.reading.conftest import fresh

__all__ = ["entries_read", "fresh", "insert", "new_database", "server"]


@pytest.fixture
def record(fresh):
    return PostgresRecordOfWork(fresh.engine("running"), in_memory=True)


@pytest.fixture
def elsewhere(fresh):
    """The record as another process adds to it, such as the web application."""
    return fresh.record()


@pytest.fixture
def restarted(wired, outside, fresh, clock, settings):
    """A runner that holds nothing in memory, over the same record: each call is another start."""

    def start():
        record = PostgresRecordOfWork(fresh.engine("running"), in_memory=True)
        return Runner(
            wire(settings, changed(outside, record=record), clock=clock, credential=CREDENTIAL),
            clock,
        )

    return start


@pytest.fixture
def runner(wired, clock):
    return Runner(wired, clock)


@pytest.fixture
def finishes(fresh):
    """Puts in one finished work by the name given, with any more entries after its own."""

    def put(work, *more):
        put_in(fresh, [*renamed(finished_work(), work), *more])
        return work

    return put


@pytest.fixture
def reads(monkeypatch):
    """The name of each work read whole, in order. A test clears it between passes."""
    found = []
    read = works_in_memory.entries_of_each

    def spied(connection, works):
        found.extend(works)
        return read(connection, works)

    monkeypatch.setattr(works_in_memory, "entries_of_each", spied)
    return found


@pytest.fixture
def waits_at_decide(fresh, outside, clock, settings):
    """Puts in work that a fact started, which waits at Decide for the client's answer, as a pass
    leaves one."""
    left = InMemoryRecord()
    parts = changed(outside, record=left, member_record=InMemoryMemberRecord())
    Runner(wire(settings, parts, clock=clock, credential=CREDENTIAL), clock).one_pass()
    [started] = [entry.work for entry in left.kept if isinstance(entry, Happened)]

    def put(work):
        put_in(fresh, renamed(left.entries(started), work))
        return work

    return put
