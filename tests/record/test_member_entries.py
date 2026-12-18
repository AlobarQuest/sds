"""Entries about a member: their order, repeats and conflicts, one add at a time, and whole rows."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import DBAPIError

from sds.members_and_directives.people import Client, Member
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import ConflictError, Moved
from sds.orchestrator.stages import Stage
from sds.record.bodies import MEMBER_KINDS
from sds.record.errors import CantBeKeptError, NotAddedError, UnknownKindError, UnreadableEntryError
from sds.record.member_entries import MemberEntry, MemberName, Reported
from sds.record.rows import MEMBER_ROWS, is_same_entry
from sds.record.samples import (
    INSTANCE,
    MODULE,
    NOON,
    about_member,
    onboarded,
    onboarding_approved,
    reported_about,
)

NUMBERS = range(len(about_member(MemberName("a", "b"))))


def test_a_member_is_named_as_member_names_it():
    member = Member("app-1", Client("client-1", "a passkey"))
    assert MemberName.of(member) == MemberName(client="client-1", name="app-1")


@pytest.mark.parametrize(("client", "name"), [("", "app"), ("client", " "), (None, "app")])
def test_a_member_has_two_names(client, name):
    with pytest.raises(ValueError, match="needs a name"):
        MemberName(client=client, name=name)


@pytest.mark.parametrize(
    "wrong",
    [
        {"fact": ""},
        {"fact": " \n"},
        {"happened": ""},
        {"happened": None},
        {"member": Member("app-1", Client("client-1", "a passkey"))},
        {"at": datetime(2026, 1, 1)},
        {"by": "a module"},
    ],
    ids=str,
)
def test_a_reported_fact_holds_each_of_its_parts(member, wrong):
    entry = reported_about(member)[0]
    with pytest.raises(ValueError):
        replace(entry, **wrong)


def test_the_samples_hold_every_actor_kind(member):
    assert {entry.by.kind for entry in about_member(member)} == set(ActorKind)


def test_every_member_kind_is_in_the_samples(member):
    assert set(MEMBER_KINDS) == {type(entry) for entry in about_member(member)}


@pytest.mark.parametrize("number", NUMBERS)
def test_an_entry_about_a_member_comes_back_as_it_was_added(member_record, member, number):
    entries = about_member(member)[: number + 1]
    for entry in entries:
        member_record.add(entry)
    added, kept = entries[number], member_record.entries(member)[number]
    assert is_same_entry(kept, added)
    assert repr(kept) == repr(added)


def test_entries_come_back_in_the_order_they_were_added(database, member_record, member):
    # Reversed, all but onboarding's entry after the client's approval, which the record requires.
    chain = (*onboarding_approved(member), onboarded(member))
    others = tuple(entry for entry in about_member(member) if entry not in chain)
    entries = (*others[::-1], *chain)
    for entry in entries:
        member_record.add(entry)
    assert member_record.entries(member) == entries
    assert database.member_rows(member, "number") == [(n,) for n in range(1, len(entries) + 1)]


def test_a_member_that_is_not_here_has_no_entries(member_record, member):
    assert member_record.entries(member) == ()


def test_each_member_has_its_own_entries_and_numbers(database, member_record, member):
    others = (replace(member, name="member-2"), replace(member, client=f"{member.client}-other"))
    for name in (member, *others):
        for entry in reported_about(name)[:2]:
            member_record.add(entry)
        assert member_record.entries(name) == reported_about(name)[:2]
        assert database.member_rows(name, "number") == [(1,), (2,)]


def test_a_repeat_adds_nothing_and_keeps_the_first_time(member_record, member):
    entry = reported_about(member)[0]
    member_record.add(entry)
    member_record.add(replace(entry, at=entry.at + timedelta(hours=1)))
    (kept,) = member_record.entries(member)
    assert is_same_entry(kept, entry)


@pytest.mark.parametrize(
    "other", [{"happened": "a backup failed"}, {"by": INSTANCE}], ids=["happened", "by"]
)
def test_a_conflicting_entry_is_refused_by_name(member_record, member, other):
    entry = reported_about(member)[0]
    member_record.add(entry)
    with pytest.raises(ConflictError, match=f"another Reported named {entry.fact}") as refused:
        member_record.add(replace(entry, **other))
    assert "failed" not in str(refused.value)
    assert member_record.entries(member) == (entry,)


def test_a_fact_that_recurs_is_a_new_name_each_time(member_record, member):
    """A nightly fact has a new name each night, so the second night isn't a conflict."""
    first, second = reported_about(member)[:2]
    assert first.happened == second.happened
    member_record.add(first)
    member_record.add(second)
    assert member_record.entries(member) == (first, second)


@dataclass(frozen=True, kw_only=True)
class AnotherReported(Reported):
    pass


@dataclass(frozen=True, kw_only=True)
class Bare(MemberEntry):
    by_whom = frozenset(ActorKind)


def test_an_entry_of_an_unknown_kind_is_refused_by_name(member_record, member):
    entry = reported_about(member)[0]
    unknown = [
        AnotherReported(member=member, fact="f", happened="h", by=MODULE, at=NOON),
        Bare(member=member, by=MODULE, at=NOON),
        Moved(work="work", stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON),
        object(),
    ]
    for value in unknown:
        with pytest.raises(UnknownKindError, match="no such kind of entry"):
            member_record.add(value)
    assert member_record.entries(member) == ()
    member_record.add(entry)


def test_the_work_record_refuses_an_entry_about_a_member(record, member):
    with pytest.raises(UnknownKindError):
        record.add(reported_about(member)[0])


@pytest.mark.parametrize(
    "at",
    [
        datetime(2026, 1, 1, tzinfo=timezone(timedelta(microseconds=-1))),
        datetime(9999, 12, 31, 23, tzinfo=timezone(timedelta(hours=-5))),
    ],
)
def test_a_time_that_would_not_come_back_is_refused(member_record, member, at):
    entry = replace(reported_about(member)[0], at=at)
    with pytest.raises(CantBeKeptError, match=f"{member.client}, {member.name}: Reported"):
        member_record.add(entry)
    assert member_record.entries(member) == ()


def test_a_name_the_database_cannot_hold_is_refused_by_name(member_record, member):
    entry = reported_about(member)[0]
    with pytest.raises(NotAddedError, match="Reported, isn't known to be added"):
        member_record.add(replace(entry, fact="a\x00b"))
    assert member_record.entries(member) == ()


UNREADABLE = [
    {"kind": "Another"},
    {"kind": "Moved"},
    {"name": ""},
    {"zone": "Nowhere/Nothing"},
    {"body": "[]"},
    {"body": '{"happened": 5}'},
    {"body": '{"happened": "a", "more": "a-secret"}'},
    {"body": "{}"},
    {"body": '{"happened": "a", "kind": "k"}'},
    {"body": '{"happened": "a", "values": [["from", "1.9"]]}'},
    {"body": '{"happened": "a", "kind": null, "values": []}'},
    {"body": '{"happened": "a", "kind": "k", "values": [["from"]]}'},
    {"body": '{"happened": "a", "kind": "k", "values": [["a", "1"], ["a", "2"]]}'},
]


@pytest.mark.parametrize("wrong", UNREADABLE, ids=str)
def test_a_row_that_cannot_be_read_whole_raises_and_is_not_left_out(
    database, member_record, insert_member, member, wrong
):
    with database.engine("running").begin() as connection:
        insert_member(connection, member, **wrong)
    where = f"{member.client}, {member.name}: entry 1"
    with pytest.raises(UnreadableEntryError, match=where) as refused:
        member_record.entries(member)
    assert "a-secret" not in str(refused.value)
    assert refused.value.__cause__ is None
    with pytest.raises(UnreadableEntryError):
        member_record.add(reported_about(member)[1])
    assert len(database.member_rows(member)) == 1


@pytest.mark.parametrize("blank", [{"client": ""}, {"member": " \t"}], ids=str)
def test_the_database_refuses_an_entry_about_no_member(
    state, database, insert_member, member, blank
):
    with pytest.raises(DBAPIError) as refused, database.engine("owner").begin() as connection:
        insert_member(connection, member, **blank)
    assert state(refused) == "23514"


def test_a_row_put_in_past_the_path_is_read_as_the_entry_it_holds(
    database, member_record, insert_member, member
):
    with database.engine("running").begin() as connection:
        insert_member(connection, member)
    (kept,) = member_record.entries(member)
    assert kept == Reported(
        member=member,
        fact="a fact",
        happened="a backup ran",
        by=MODULE,
        at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_a_row_is_what_the_entry_holds(member):
    entry = reported_about(member)[0]
    row = MEMBER_ROWS.row_of(entry)
    assert row == {
        "client": member.client,
        "member": member.name,
        "kind": "Reported",
        "name": entry.fact,
        "by_kind": entry.by.kind.value,
        "by_name": entry.by.name,
        "at": entry.at,
        "zone": "+00:00",
        "body": {"happened": entry.happened},
    }


def test_the_same_entry_twice_at_once_gives_one(database, threads, held_member, member):
    entry = reported_about(member)[0]
    with held_member(member):
        for _ in range(2):
            threads.start(database.member_record().add, entry)
        threads.wait_until_held(2)
        assert database.member_rows(member) == []
    threads.finish()
    assert threads.errors == []
    assert database.member_record().entries(member) == (entry,)


def test_different_entries_at_one_key_at_once_give_one_and_one_conflict(
    database, threads, held_member, member
):
    entry = reported_about(member)[0]
    others = (entry, replace(entry, happened="another"))
    with held_member(member):
        for each in others:
            threads.start(database.member_record().add, each)
        threads.wait_until_held(2)
    threads.finish()
    assert [type(error) for error in threads.errors] == [ConflictError]
    (kept,) = database.member_record().entries(member)
    assert kept in others


def test_an_insert_past_the_path_waits_and_goes_last(
    database, threads, held_member, insert_member, member
):
    """The database gives the number, whoever adds and whatever number they ask for."""
    entry = reported_about(member)[0]
    database.member_record().add(entry)

    def past_the_path():
        with database.engine("running").begin() as connection:
            insert_member(connection, member, number=-5)

    with held_member(member):
        threads.start(past_the_path)
        threads.wait_until_held(1)
    threads.finish()
    assert threads.errors == []
    assert database.member_rows(member, "number, name") == [(1, entry.fact), (2, "a fact")]


def test_a_later_commit_does_not_change_the_order(database, threads, insert_member, member):
    entry = reported_about(member)[0]
    with database.engine("running").begin() as connection:
        insert_member(connection, member)
        threads.start(database.member_record().add, entry)
        threads.wait_until_held(1)
        assert database.member_record().entries(member) == ()
    threads.finish()
    assert threads.errors == []
    assert database.member_rows(member, "name") == [("a fact",), (entry.fact,)]


@pytest.mark.parametrize("other", ["another member", "another client", "a work"])
def test_other_members_and_work_do_not_wait(database, threads, held_member, member, other):
    names = {
        "another member": replace(member, name="member-2"),
        "another client": replace(member, client=f"{member.client}-other"),
    }
    with held_member(member):
        if other == "a work":
            threads.start(
                database.record().add,
                Moved(
                    work=f"work-{member.client}", stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON
                ),
            )
        else:
            threads.start(database.member_record().add, reported_about(names[other])[0])
        threads.finish()
    assert threads.errors == []


def test_a_row_with_a_kind_holds_its_kind_and_its_values_in_their_names_order(member):
    entry = reported_about(member)[-1]
    body = MEMBER_ROWS.row_of(entry)["body"]
    assert body == {
        "happened": entry.happened,
        "kind": "kind-of-fact-made-up",
        "values": [["from", "1.9"], ["to", entry.values[1][1]]],
    }


def test_a_fact_with_a_kind_is_the_same_entry_whatever_order_its_values_arrive_in(member):
    entry = reported_about(member)[-1]
    assert replace(entry, values=entry.values[::-1]) == entry
    assert entry.values == tuple(sorted(entry.values))


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        ({"kind": None}, "no kind holds no values"),
        ({"kind": " "}, "a name, or there's none"),
        ({"kind": 7}, "a name, or there's none"),
        ({"by": INSTANCE}, "by a module"),
        ({"values": [("from", "1")]}, "tuple of pairs"),
        ({"values": (("from", ""),)}, "its name and its text"),
        ({"values": (("from", 1),)}, "its name and its text"),
        ({"values": (("from",),)}, "its name and its text"),
        ({"values": (("from", "1"), ("from", "2"))}, "each of its values once"),
    ],
    ids=str,
)
def test_a_fact_with_a_kind_that_isnt_whole_is_refused(member, wrong, message):
    with pytest.raises(ValueError, match=message):
        replace(reported_about(member)[-1], **wrong)
