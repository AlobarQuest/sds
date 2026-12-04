"""Rule 28: the record only adds a `Made`. There's no path that changes one, and the database
refuses a change made around the path."""

from dataclasses import replace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.orchestrator.entries import ConflictError, Made
from tests.record.made.conftest import CANDIDATE, made_of

CHANGES = (
    "UPDATE record.entries SET body = '{}' WHERE work = :work",
    "DELETE FROM record.entries WHERE work = :work",
)


def test_rule_28_a_different_made_is_refused_and_a_correction_is_a_new_round(record, work):
    made = made_of(work)
    record.add(made)
    with pytest.raises(ConflictError):
        record.add(made_of(work, replace(CANDIDATE, commit="f" * 40)))
    correction = made_of(work, replace(CANDIDATE, commit="f" * 40), round=2)
    record.add(correction)
    assert record.entries(work) == (made, correction)


@pytest.mark.parametrize("statement", CHANGES)
def test_rule_28_the_database_refuses_to_change_or_remove_a_made(database, record, work, statement):
    made = made_of(work)
    record.add(made)
    with pytest.raises(DBAPIError, match="only added to"), database.engine("owner").begin() as c:
        c.execute(text(statement), {"work": work})
    assert record.entries(work) == (made,)
    assert type(record.entries(work)[0]) is Made
