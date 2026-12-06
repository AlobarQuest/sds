"""`POST /answers` with an acceptance, on the PostgreSQL record, through the real conveyor (D-132).

The flow's record keeps each entry in memory, for f1's helpers, and adds it to PostgreSQL too; the
conveyor and the route both read PostgreSQL, so each sees what the other added.
"""

import pytest

from tests.record.reading.conftest import AlsoOnPostgres

ANSWERS = "/answers"


class OnPostgres(AlsoOnPostgres):
    """Adds to memory and to PostgreSQL, and reads PostgreSQL."""

    def entries(self, work):
        return tuple(self.record.entries(work))


@pytest.fixture
def record(database):
    return OnPostgres(database.record())


@pytest.fixture
def flow(flow, record):
    flow.record = record
    return flow


@pytest.fixture
def acceptance_body(flow):
    """An acceptance of the flow's round 1, with any field changed."""
    body = {"work": flow.work, "round": 1, "answer": "accept"}
    return lambda **changes: body | changes


@pytest.fixture
def wrong_token(headers):
    return headers(authorization="Bearer made-up-token-the-checker-doesnt-know")
