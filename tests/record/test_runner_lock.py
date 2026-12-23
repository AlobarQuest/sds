"""The lock that lets one runner act on a record, on a real database."""

import time

import pytest
from sqlalchemy import select

from sds.record.engine import open_engine
from sds.record.postgres_record import lock_on
from sds.record.runner_lock import RunnerLock

# The most seconds PostgreSQL may take to end a session whose connection closed, and free its lock.
FREED_WITHIN = 5.0


def takes_it_once_its_freed(lock):
    """Whether `lock` is taken within `FREED_WITHIN`: the server frees the one before it a moment
    after that one's connection closes."""
    end = time.monotonic() + FREED_WITHIN
    while not lock.take():
        if time.monotonic() >= end:
            return False
        time.sleep(0.01)
    return True


@pytest.fixture
def lock(database):
    """Builds a lock as a process of its own has it: on an engine nothing else uses."""
    made = []

    def build(on=database):
        engine = open_engine(on.address("running"))
        made.append((RunnerLock(engine), engine))
        return made[-1][0]

    yield build
    for held, engine in made:
        held.release()
        engine.dispose()


def test_one_holds_it_at_a_time_and_the_next_takes_it_once_its_let_go(lock):
    first, second = lock(), lock()
    assert first.take() is True
    assert second.take() is False
    assert (first.held(), second.held()) == (True, False)

    first.release()
    assert first.held() is False
    assert takes_it_once_its_freed(second)
    assert second.held() is True


def test_a_cut_connection_loses_it_and_the_next_takes_it(lock, database):
    first, second = lock(), lock()
    first.take()
    holder = (
        "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted AND database ="
        f" (SELECT oid FROM pg_database WHERE datname = '{database.name}')"
    )
    database.server.run(f"SELECT pg_terminate_backend(pid) FROM ({holder}) AS held")

    assert first.held() is False
    assert takes_it_once_its_freed(second)
    assert first.held() is False


def test_each_record_has_its_own(lock, new_database):
    assert lock().take() is True
    assert lock(new_database().in_service()).take() is True


def test_it_never_meets_the_records_own_locks(lock, database, work):
    held = lock()
    assert held.take() is True
    with database.engine("running").begin() as connection:
        # The record's lock on a work, whose key is any whole number of 64 bits, and the same key
        # written as one number.
        connection.execute(select(lock_on(work)))
        same = connection.exec_driver_sql(
            "SELECT pg_try_advisory_xact_lock((5456979::bigint << 32) | 1)"
        )
        assert same.scalar_one() is True
