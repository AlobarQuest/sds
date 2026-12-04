"""The "add an answer" path at the door "something happened", on the PostgreSQL record: an answer
before Decide's call adds no row, and after it the first answer is kept and a different one refused.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, taken as it is.
"""

import secrets

import pytest

from sds.decide.answering import CantAnswer
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.entries import Answer, Answered
from tests.decide.conftest import called, cant_answer
from tests.record.conftest import database, server

__all__ = ["database", "server"]


@pytest.fixture
def flow(flow):
    flow.work = f"work-{secrets.token_hex(6)}"
    return flow


@pytest.fixture
def on_postgresql(happened, database):
    """The work, run in memory to Decide, with its entries copied to PostgreSQL in their order."""
    record = database.record()
    for entry in happened.record.kept:
        record.add(entry)
    return record


def answers(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Answered]


def test_an_answer_before_decides_call_adds_no_row(happened, answer, on_postgresql):
    before = list(on_postgresql.entries(happened.work))
    cant_answer(answer(record=on_postgresql), CantAnswer.NOT_ASKED)
    assert list(on_postgresql.entries(happened.work)) == before


def test_after_decides_call_the_first_answer_is_kept_and_another_refused(
    happened, answer, arrival, on_postgresql
):
    on_postgresql.add(called(happened))
    assert answer(arrival(answer=Answer.REFUSE), record=on_postgresql) == STORED
    found = answer(arrival(answer=Answer.APPROVE), record=on_postgresql)
    assert found.refusal is Refusal.ANOTHER_ANSWER
    kept = answers(on_postgresql, happened.work)
    assert [entry.answer for entry in kept] == [Answer.REFUSE]
