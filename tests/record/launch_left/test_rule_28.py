"""Rule 28: the record only adds a launch left. The same one again adds nothing, a different one in
the same round is a conflict, another round has its own, and the database refuses a change made
around the path."""

from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from sds.orchestrator.entries import ConflictError, LaunchLeft, WhyLeft
from tests.record.launch_left.conftest import left_of

CHANGES = (
    "UPDATE record.entries SET body = '{}' WHERE work = :work",
    "DELETE FROM record.entries WHERE work = :work",
)


def test_rule_28_the_same_launch_left_again_adds_nothing(either, work):
    left = left_of(work)
    either.add(left)
    either.add(replace(left, at=left.at + timedelta(days=1)))
    assert either.entries(work) == (left,)
    assert either.entries(work)[0].at == left.at


def test_rule_28_a_different_launch_left_in_one_round_is_a_conflict(either, work):
    left = left_of(work)
    either.add(left)
    with pytest.raises(ConflictError):
        either.add(left_of(work, WhyLeft.COULDNT_CHECK))
    assert either.entries(work) == (left,)


def test_rule_28_each_round_has_its_own(either, work):
    first, second = left_of(work), left_of(work, WhyLeft.COULDNT_CHECK, round=2)
    either.add(first)
    either.add(second)
    assert either.entries(work) == (first, second)


@pytest.mark.parametrize("statement", CHANGES)
def test_rule_28_the_database_refuses_to_change_or_remove_a_launch_left(
    database, record, work, statement
):
    left = left_of(work)
    record.add(left)
    with pytest.raises(DBAPIError, match="only added to"), database.engine("owner").begin() as c:
        c.execute(text(statement), {"work": work})
    assert record.entries(work) == (left,)
    assert type(record.entries(work)[0]) is LaunchLeft
