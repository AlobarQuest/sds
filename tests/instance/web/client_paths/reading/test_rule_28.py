"""Rule 28, the read route's part: a read adds no row to the record, whatever its answer."""

import pytest
from sqlalchemy import text

from tests.instance.web.client_paths.conftest import EACH_READ, ONE_ONBOARDING, CantCheck
from tests.record.reading.conftest import asked_for


def every_row(fresh):
    with fresh.engine("owner").connect() as connection:
        return [tuple(row) for row in connection.execute(text("SELECT * FROM record.entries"))]


@pytest.mark.parametrize("path", EACH_READ)
@pytest.mark.parametrize(
    ("case", "status"),
    [("read", 200), ("token refused", 400), ("couldn't check", 503), ("no credential", 403)],
)
def test_rule_28_a_read_adds_no_row(read, fresh, headers, make_flow, path, case, status):
    asked_for(make_flow("work-a"))
    rows = every_row(fresh)
    response = {
        "read": lambda: read(path=path),
        "token refused": lambda: read(headers(authorization="Bearer made-up-other"), path=path),
        "couldn't check": lambda: read(checker=CantCheck(), path=path),
        "no credential": lambda: read(headers(credential=None), path=path),
    }[case]()
    # The member has no onboarding, so a read of it is refused.
    none = path == ONE_ONBOARDING and case == "read"
    assert response.status_code == (400 if none else status)
    assert every_row(fresh) == rows
