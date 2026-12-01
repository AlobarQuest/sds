"""The "something happened" door's three answers, on the record in memory and on PostgreSQL."""

import secrets
from dataclasses import replace
from datetime import datetime, timedelta, tzinfo

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.intake.something_happened import something_happened
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.entries import ConflictError
from sds.record.engine import open_engine
from sds.record.errors import CantBeKeptError, NotAddedError, SecretInEntryError
from sds.record.member_entries import Reported
from sds.record.postgres_record import PostgresMemberRecord
from sds.record.samples import WARDEN


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def record(request):
    return request.getfixturevalue("in_memory" if request.param == "in memory" else "postgres")


def _as_entry(fact):
    return Reported(**vars(fact))


def test_a_whole_fact_is_stored_and_comes_back(record, portfolio, reported):
    fact = reported(happened='a dependency update is open: "é", \U0001f600, \\, and a\nline')
    assert something_happened(record, portfolio, fact) == STORED
    assert record.entries(fact.member) == (_as_entry(fact),)


def test_a_fact_sent_again_is_stored_again_and_adds_nothing(record, portfolio, reported):
    fact = reported()
    for again in (fact, fact, replace(fact, at=fact.at + timedelta(hours=1))):
        assert something_happened(record, portfolio, again).taken is Taken.STORED
    [entry] = record.entries(fact.member)
    assert entry.at == fact.at


def test_the_next_nights_fact_is_a_new_entry(record, portfolio, reported):
    facts = [reported(), reported(fact="backup 2026-01-02", at=reported().at + timedelta(days=1))]
    for fact in facts:
        assert something_happened(record, portfolio, fact).taken is Taken.STORED
    assert record.entries(facts[0].member) == tuple(_as_entry(fact) for fact in facts)


def test_another_fact_under_a_stored_name_is_refused_as_a_conflict(record, portfolio, reported):
    something_happened(record, portfolio, reported())
    answer = something_happened(record, portfolio, reported(by=WARDEN))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.A_CONFLICT
    assert answer.reason == "another fact is stored under its name"
    assert record.entries(reported().member) == (_as_entry(reported()),)


def test_unread_members_give_couldnt_check_with_their_reason(record, reported):
    answer = something_happened(record, Unread("the members' list timed out"), reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert "the members' list timed out" in answer.reason
    assert record.entries(reported().member) == ()


def test_a_fact_about_another_member_is_refused(record, portfolio, reported):
    other = replace(reported().member, name="member-3")
    answer = something_happened(record, portfolio, reported(member=other))
    assert answer.refusal is Refusal.NOT_A_MEMBER
    assert record.entries(other) == ()


def test_each_listed_member_can_have_facts(record, portfolio, reported):
    for listed in portfolio.members:
        fact = reported(member=replace(reported().member, name=listed.name))
        assert something_happened(record, portfolio, fact).taken is Taken.STORED


def test_a_record_that_cant_be_reached_gives_couldnt_check(portfolio, reported):
    unreached = PostgresMemberRecord(
        open_engine("postgresql://nobody@127.0.0.1:1/sds_test_unreached")
    )
    answer = something_happened(unreached, portfolio, reported())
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
    answer = something_happened(
        spy, portfolio, reported(at=datetime(2026, 1, 1, tzinfo=_GivesOnce()))
    )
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
    answer = something_happened(postgres, portfolio, reported(fact=name))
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
    answer = something_happened(_Refuses(error), portfolio, reported())
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert answer.reason == refusal.value
