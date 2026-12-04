"""The "something happened" door's three answers, on the record in memory and on PostgreSQL."""

import secrets
from dataclasses import replace
from datetime import datetime, timedelta, tzinfo

import pytest

from sds.intake.add_a_request import add_a_request
from sds.intake.answers import STORED, Refusal, Taken, started
from sds.intake.something_happened import FACTS_WORK, facts_work
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.entries import ConflictError, Happened
from sds.orchestrator.stages import Stage
from sds.record.engine import open_engine
from sds.record.errors import CantBeKeptError, NotAddedError, SecretInEntryError
from sds.record.member_entries import MemberName, Reported
from sds.record.postgres_record import PostgresMemberRecord
from sds.record.samples import WARDEN
from tests.intake.conftest import happened
from tests.orchestrator.conftest import InMemoryRecord


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def record(request):
    return request.getfixturevalue("in_memory" if request.param == "in memory" else "postgres")


def _as_entry(fact):
    return Reported(**vars(fact))


def test_a_whole_fact_is_stored_and_comes_back(record, portfolio, reported):
    fact = reported(happened='a dependency update is open: "é", \U0001f600, \\, and a\nline')
    assert happened(record, portfolio, fact) == STORED
    assert record.entries(fact.member) == (_as_entry(fact),)


def test_a_fact_sent_again_is_stored_again_and_adds_nothing(record, portfolio, reported):
    fact = reported()
    for again in (fact, fact, replace(fact, at=fact.at + timedelta(hours=1))):
        assert happened(record, portfolio, again).taken is Taken.STORED
    [entry] = record.entries(fact.member)
    assert entry.at == fact.at


def test_the_next_nights_fact_is_a_new_entry(record, portfolio, reported):
    facts = [reported(), reported(fact="backup 2026-01-02", at=reported().at + timedelta(days=1))]
    for fact in facts:
        assert happened(record, portfolio, fact).taken is Taken.STORED
    assert record.entries(facts[0].member) == tuple(_as_entry(fact) for fact in facts)


def test_another_fact_under_a_stored_name_is_refused_as_a_conflict(record, portfolio, reported):
    happened(record, portfolio, reported())
    answer = happened(record, portfolio, reported(by=WARDEN))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.A_CONFLICT
    assert answer.reason == "another fact is stored under its name"
    assert record.entries(reported().member) == (_as_entry(reported()),)


def test_unread_members_give_couldnt_check_with_their_reason(record, reported):
    answer = happened(record, Unread("the members' list timed out"), reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert "the members' list timed out" in answer.reason
    assert record.entries(reported().member) == ()


def test_a_fact_about_another_member_is_refused(record, portfolio, reported):
    other = replace(reported().member, name="member-3")
    answer = happened(record, portfolio, reported(member=other))
    assert answer.refusal is Refusal.NOT_A_MEMBER
    assert record.entries(other) == ()


def test_each_listed_member_can_have_facts(record, portfolio, reported):
    for listed in portfolio.members:
        fact = reported(member=replace(reported().member, name=listed.name))
        assert happened(record, portfolio, fact).taken is Taken.STORED


def test_a_record_that_cant_be_reached_gives_couldnt_check(portfolio, reported):
    unreached = PostgresMemberRecord(
        open_engine("postgresql://nobody@127.0.0.1:1/sds_test_unreached")
    )
    answer = happened(unreached, portfolio, reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the record didn't take it: NotAddedError"


def test_the_record_itself_cant_keep_a_nul_in_a_name(postgres, reported):
    """Why the door refuses it by name: past the door, every retry would be couldn't check."""
    with pytest.raises(NotAddedError):
        postgres.add(_as_entry(reported(fact="backup\x00")))
    assert postgres.entries(reported().member) == ()


class _GivesOnce(tzinfo):
    """A zone that gives its offset once, then raises: the door's first look passes."""

    def __init__(self):
        self.asked = 0

    def utcoffset(self, dt):
        self.asked += 1
        if self.asked > 1:
            raise RuntimeError("no offset")
        return timedelta(0)


def test_a_fact_that_cant_be_read_whole_gives_couldnt_check(spy, portfolio, reported):
    answer = happened(spy, portfolio, reported(at=datetime(2026, 1, 1, tzinfo=_GivesOnce())))
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the fact couldn't be read whole: RuntimeError"
    assert spy.calls == []


def test_a_long_random_fact_name_is_refused_before_the_database_refuses_it(
    postgres, portfolio, reported
):
    """PostgreSQL refuses a key past its index's limit, so past the door each retry fails."""
    name = secrets.token_hex(1500)
    with pytest.raises(NotAddedError):
        postgres.add(_as_entry(reported(fact=name)))
    answer = happened(postgres, portfolio, reported(fact=name))
    assert answer.refusal is Refusal.CANT_BE_KEPT


class _Refuses:
    """A record that refuses every entry with one of the record's own refusals."""

    def __init__(self, error):
        self.error = error

    def entries(self, member):
        return ()

    def add(self, entry):
        raise self.error


@pytest.mark.parametrize(
    ("error", "refusal"),
    [
        (SecretInEntryError("Reported holds a secret's shape: GitHub token"), Refusal.A_SECRET),
        (CantBeKeptError("it can't be kept"), Refusal.CANT_BE_KEPT),
        (ConflictError("another is there"), Refusal.A_CONFLICT),
    ],
    ids=["a secret", "can't be kept", "a conflict"],
)
def test_what_the_record_refuses_is_refused_by_name(portfolio, reported, error, refusal):
    answer = happened(_Refuses(error), portfolio, reported())
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert answer.reason == refusal.value


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def records(request):
    """The member's record and the work's, both in memory or both on PostgreSQL."""
    if request.param == "in memory":
        return request.getfixturevalue("in_memory"), InMemoryRecord()
    return request.getfixturevalue("postgres"), request.getfixturevalue("postgres_work_record")


def test_a_fact_whose_rule_gives_a_kind_starts_one_work_named_in_the_answer(
    records, portfolio, of_a_kind
):
    record, works = records
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    assert happened(record, portfolio, fact, works) == started(work)
    assert record.entries(fact.member) == (Reported(**vars(fact)),)
    assert works.entries(work) == (
        Happened(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=fact.by,
            at=fact.at,
            client=fact.member.client,
            member=fact.member.name,
            fact=fact.fact,
            kind="made-up change",
        ),
    )


def test_a_fact_whose_rule_gives_none_is_stored_and_starts_no_work(records, portfolio, of_a_kind):
    record, works = records
    fact = of_a_kind(values=(("from", "1.9"), ("to", "1.9")))
    assert happened(record, portfolio, fact, works) == STORED
    assert record.entries(fact.member) == (Reported(**vars(fact)),)
    assert works.entries(facts_work(fact.member, fact.fact)) == ()


def test_a_fact_with_no_kind_starts_no_work(spy, work_spy, portfolio, reported):
    assert happened(spy, portfolio, reported(), work_spy) == STORED
    assert work_spy.calls == []


def test_no_two_facts_name_the_same_work(member):
    """Names that hold the joins a plain join would use."""
    name = MemberName.of(member)
    names = {
        facts_work(name, "a, b"),
        facts_work(replace(name, name=f"{name.name}, a"), "b"),
        facts_work(replace(name, client=f"{name.client}, {name.name}"), "a, b"),
        facts_work(name, '"a", "b"'),
    }
    assert len(names) == 4
    assert all(each.startswith(FACTS_WORK) for each in names)


def test_a_fact_whose_works_name_is_over_its_cap_is_refused_before_anything_is_stored(
    spy, work_spy, portfolio, of_a_kind
):
    """Each part fits its own cap; together, with the prefix, they don't."""
    fact = of_a_kind(fact="f" * 500, member=replace(of_a_kind().member, name="member-1"))
    answer = happened(spy, portfolio, fact, work_spy)
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert answer.reason.endswith("its work's name is over 512 bytes")
    assert (spy.calls, work_spy.calls) == ([], [])


def test_a_request_whose_name_is_a_facts_works_is_refused_and_stores_nothing(
    work_spy, checker, portfolio, asked, of_a_kind
):
    fact = of_a_kind()
    for name in (FACTS_WORK, f"{FACTS_WORK}a page", facts_work(fact.member, fact.fact)):
        answer = add_a_request(work_spy, checker, portfolio, asked(name=name))
        assert answer.refusal is Refusal.A_FACTS_NAME
    assert work_spy.calls == []


def test_a_request_stored_first_under_any_name_it_may_take_doesnt_stop_a_facts_work(
    in_memory, work_record, checker, portfolio, asked, of_a_kind
):
    fact = of_a_kind()
    work = facts_work(fact.member, fact.fact)
    for name in (fact.fact, work.removeprefix(FACTS_WORK), work[1:], f" {work}"):
        assert add_a_request(work_record, checker, portfolio, asked(name=name)).taken is (
            Taken.STORED
        )
    answer = happened(in_memory, portfolio, fact, work_record)
    assert answer == started(work)
    [first] = work_record.entries(work)
    assert type(first) is Happened
