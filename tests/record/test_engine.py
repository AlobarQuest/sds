"""An address can hold a password, and a row holds what a client said. No error repeats either."""

import traceback
from dataclasses import replace

import pytest
from sqlalchemy import text

from sds.checks.result import Answer
from sds.orchestrator.entries import Moved, Stopped
from sds.record.engine import open_engine
from sds.record.errors import BadAddressError, NotAddedError
from sds.record.migration_check import check_migrations
from sds.record.postgres_record import PostgresRecord
from sds.record.samples import every_kind

# A stand-in for a password, which isn't one.
MARKER = "a-marker"
GONE = f"postgresql://someone:{MARKER}@localhost:1/sds_test_nothing"


def shown(error):
    """Everything an error could show: its chain, and what is kept beside it."""
    lines = traceback.format_exception(error)
    while error is not None:
        lines += [str(error), repr(error)]
        error = error.__cause__
    return "\n".join(lines)


@pytest.mark.parametrize(
    "address",
    [
        "",
        MARKER,
        f"postgresql://someone:one@{MARKER}:two@host:{MARKER}/name",
        f"postgresql://someone:{MARKER}@host:port/name",
        f"sqlite:///{MARKER}",
        f"mysql://someone:{MARKER}@host/name",
        f"nothing://someone:{MARKER}@host/name",
    ],
)
def test_an_address_that_cannot_be_used_is_refused_and_not_repeated(address):
    with pytest.raises(BadAddressError) as refused:
        open_engine(address)
    assert MARKER not in shown(refused.value)
    result = check_migrations(address)
    assert result.answer is Answer.COULDNT_CHECK
    assert MARKER not in str(result)


def test_a_database_that_cannot_be_reached_is_named_without_its_password(work):
    record = PostgresRecord(open_engine(GONE))
    with pytest.raises(NotAddedError, match=f"{work}: Moved at Intake, round 1") as refused:
        record.add(every_kind(work)[0])
    assert MARKER not in shown(refused.value)
    with pytest.raises(Exception, match="refused|failed") as unread:
        record.entries(work)
    assert MARKER not in shown(unread.value)
    result = check_migrations(GONE)
    assert result.answer is Answer.COULDNT_CHECK
    assert MARKER not in str(result)


def test_what_the_database_says_about_a_row_is_not_repeated(new_database, work):
    """PostgreSQL's message for a refused row holds the row."""
    database = new_database().in_service()
    with database.engine("owner").begin() as connection:
        connection.execute(text("ALTER TABLE record.entries ADD CHECK (kind <> 'Stopped')"))
    stopped = next(entry for entry in every_kind(work) if type(entry) is Stopped)
    with pytest.raises(NotAddedError, match="23514, entries_kind_check") as refused:
        database.record().add(replace(stopped, reason=MARKER))
    assert MARKER not in shown(refused.value)
    assert database.record().entries(work) == ()


def test_an_engine_does_not_show_a_statements_values(database, work):
    with pytest.raises(Exception, match="nothing") as refused:
        with database.engine("running").connect() as connection:
            connection.execute(
                text("SELECT nothing FROM record.entries WHERE work = :work"), {"work": MARKER}
            )
    assert MARKER not in shown(refused.value)


def test_a_record_still_works_after_its_connections_are_closed(database, work):
    record = database.record()
    moved = every_kind(work)[0]
    assert type(moved) is Moved
    record.add(moved)
    database.server.run(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE usename = '{database.server.running}'"
    )
    assert record.entries(work) == (moved,)
