"""Change Manager's pages over the real instance, on a PostgreSQL record holding many works, with
what PostgreSQL read of its entries to give each page."""

import time

import pytest
from sqlalchemy import text

from sds.change_manager.application import change_manager_application
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from tests.change_manager.conftest import BUILD, client_of
from tests.record.conftest import new_database, server
from tests.record.reading.conftest import fresh, make_flow, pages

__all__ = ["fresh", "make_flow", "new_database", "pages", "server"]

READ = text(
    "SELECT coalesce(seq_tup_read, 0) + coalesce(idx_tup_fetch, 0)"
    " FROM pg_stat_all_tables WHERE relid = 'record.entries'::regclass"
)


@pytest.fixture
def record(pages):
    return pages


@pytest.fixture
def client(parts, pending, sessions, real_caller, wardens):
    return client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=real_caller,
            wardens=wardens,
        )
    )


@pytest.fixture
def cookie(sessions, token):
    return {"Cookie": f"{SESSION_COOKIE}={sessions.begin(token, int(time.time()) + 600)}"}


@pytest.fixture
def entries_read(fresh):
    """How many entries PostgreSQL has read from the record's table since it was made. A connection
    tells its count when it's asked to, so the record's own is asked first: it has one, since each
    test here asks for a page at a time."""

    def count():
        with fresh.engine("running").connect() as connection:
            connection.execute(text("SELECT pg_stat_force_next_flush()"))
        with fresh.engine("owner").connect() as connection:
            return connection.execute(READ).scalar_one()

    return count
