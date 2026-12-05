"""Rule 28, the read route's part: a read adds no row to the record, whatever its answer."""

import pytest
from sqlalchemy import text

from tests.instance.web.client_paths.conftest import CantCheck
from tests.record.reading.conftest import asked_for


def every_row(fresh):
    with fresh.engine("owner").connect() as connection:
        return [tuple(row) for row in connection.execute(text("SELECT * FROM record.entries"))]


@pytest.mark.parametrize(
    ("case", "status"),
    [("read", 200), ("token refused", 400), ("couldn't check", 503), ("no credential", 403)],
)
def test_rule_28_a_read_adds_no_row(read, fresh, headers, make_flow, case, status):
    asked_for(make_flow("work-a"))
    rows = every_row(fresh)
    response = {
        "read": lambda: read(),
        "token refused": lambda: read(headers(authorization="Bearer made-up-other")),
        "couldn't check": lambda: read(checker=CantCheck()),
        "no credential": lambda: read(headers(credential=None)),
    }[case]()
    assert response.status_code == status
    assert every_row(fresh) == rows
