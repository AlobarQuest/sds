"""Rule 21 at the "something happened" door: sending a fact again is safe. One fact starts one work,
and a fact stored with no work, after a failed add, starts its work when it's sent again."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import facts_work
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from sds.record.errors import NotAddedError
from sds.record.samples import INSTANCE, NOON
from tests.intake.conftest import happened
from tests.orchestrator.conftest import InMemoryRecord


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def records(request):
    """The member's record and the work's, both in memory or both on PostgreSQL."""
    if request.param == "in memory":
        return request.getfixturevalue("in_memory"), InMemoryRecord()
    return request.getfixturevalue("postgres"), request.getfixturevalue("postgres_work_record")


def test_rule_21_the_same_fact_sent_again_adds_nothing_and_finds_its_one_work(
    records, portfolio, of_a_kind
):
    record, works = records
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    for again in (fact, fact, replace(fact, at=fact.at + timedelta(hours=1))):
        answer = happened(record, portfolio, again, works)
        assert (answer.taken, answer.work) == (Taken.STORED, work)
    assert len(record.entries(fact.member)) == 1
    assert len(works.entries(work)) == 1


def test_rule_21_a_retry_finds_the_work_after_it_has_moved_on(
    in_memory, work_record, portfolio, of_a_kind
):
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    happened(in_memory, portfolio, fact, work_record)
    work_record.add(Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON))
    answer = happened(in_memory, portfolio, fact, work_record)
    assert (answer.taken, answer.work) == (Taken.STORED, work)
    assert len(work_record.entries(work)) == 2


class _FailsOnce(InMemoryRecord):
    def __init__(self):
        super().__init__()
        self.failed = False

    def add(self, entry):
        if not self.failed:
            self.failed = True
            raise NotAddedError("the database gave no answer")
        super().add(entry)


def test_rule_21_a_fact_stored_whose_work_wasnt_added_starts_it_when_sent_again(
    in_memory, portfolio, of_a_kind
):
    works = _FailsOnce()
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    first = happened(in_memory, portfolio, fact, works)
    assert first.taken is Taken.COULDNT_CHECK
    assert first.reason == (
        "the fact is stored, and its work isn't started: the record didn't take it: NotAddedError"
    )
    assert first.work is None
    assert len(in_memory.entries(fact.member)) == 1
    assert works.entries(work) == ()
    again = happened(in_memory, portfolio, fact, works)
    assert (again.taken, again.work) == (Taken.STORED, work)
    assert len(works.entries(work)) == 1


def test_rule_21_another_entry_first_under_the_works_name_is_refused_as_another_work(
    in_memory, work_record, portfolio, of_a_kind
):
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    work_record.add(Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON))
    answer = happened(in_memory, portfolio, fact, work_record)
    assert answer.refusal is Refusal.ANOTHER_WORK
    assert answer.reason.startswith("the fact is stored, and its work isn't started: ")
    assert len(in_memory.entries(fact.member)) == 1
    assert len(work_record.entries(work)) == 1


def test_rule_21_a_rule_that_cant_tell_stores_nothing_so_sending_again_runs_it_again(
    spy, work_spy, portfolio, of_a_kind
):
    fact = of_a_kind(values=(("from", "1.9"), ("to", "not a version")))
    for _ in range(2):
        assert happened(spy, portfolio, fact, work_spy).taken is Taken.COULDNT_CHECK
    assert (spy.calls, work_spy.calls) == ([], [])
