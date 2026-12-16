"""Rule 28: the record is only added to. The database refuses the rest, whoever asks."""

from dataclasses import replace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import sds.record.postgres_record
from sds.orchestrator.entries import ConflictError, Entry, Stopped
from sds.record.member_entries import MemberEntry
from sds.record.samples import about_member, every_kind, reported_about

CHANGES = (
    "UPDATE record.entries SET by_name = 'x' WHERE work = :work",
    "UPDATE record.entries SET number = number + 100 WHERE work = :work",
    "DELETE FROM record.entries WHERE work = :work",
    "DELETE FROM record.entries WHERE work = :work OR false",
    "TRUNCATE record.entries",
    "MERGE INTO record.entries e USING (SELECT 1) f ON e.work = :work WHEN MATCHED THEN DELETE",
)


def add_all(record, work):
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    return entries


@pytest.mark.parametrize("role", ["running", "owner", None])
@pytest.mark.parametrize("statement", CHANGES)
def test_rule_28_the_database_refuses_to_change_or_remove(database, record, work, role, statement):
    entries = add_all(record, work)
    values = {"work": work} if ":work" in statement else {}
    with pytest.raises(DBAPIError), database.engine(role).begin() as connection:
        connection.execute(text(statement), values)
    assert record.entries(work) == entries


@pytest.mark.parametrize("statement", CHANGES)
def test_rule_28_the_owner_is_refused_by_the_trigger(state, database, record, work, statement):
    add_all(record, work)
    values = {"work": work} if ":work" in statement else {}
    with pytest.raises(DBAPIError) as refused, database.engine("owner").begin() as connection:
        connection.execute(text(statement), values)
    assert state(refused) == "23000"
    assert "only added to" in str(refused.value.orig)


@pytest.mark.parametrize("statement", CHANGES)
def test_rule_28_a_session_that_passes_over_triggers_is_refused(database, record, work, statement):
    entries = add_all(record, work)
    values = {"work": work} if ":work" in statement else {}
    with pytest.raises(DBAPIError, match="only added to"), database.engine().begin() as connection:
        connection.execute(text("SET LOCAL session_replication_role = replica"))
        connection.execute(text(statement), values)
    assert record.entries(work) == entries


def test_rule_28_every_table_of_the_record_refuses(database):
    """A table that a later migration adds has to refuse too."""
    statement = text(
        "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = 'record' AND c.relkind IN ('r', 'p') AND NOT EXISTS ("
        "SELECT 1 FROM pg_trigger t WHERE t.tgrelid = c.oid AND t.tgname = 'refuse_change' "
        "AND t.tgenabled = 'A')"
    )
    with database.engine("owner").connect() as connection:
        assert connection.execute(statement).scalars().all() == []


def test_rule_28_a_record_offers_nothing_but_reading_and_adding(record, member_record):
    for each in (record, member_record):
        offered = {name for name in dir(each) if not name.startswith("_")}
        assert offered == {"entries", "add"}
    module = vars(sds.record.postgres_record)
    assert not {"update", "delete"} & set(module)


def test_rule_28_a_conflict_changes_nothing(record, work):
    entries = add_all(record, work)
    stopped = next(entry for entry in entries if type(entry) is Stopped)
    with pytest.raises(ConflictError):
        record.add(replace(stopped, reason="a correction"))
    assert record.entries(work) == entries


def test_rule_28_a_correction_is_a_new_entry(record, work):
    entries = add_all(record, work)
    stopped = next(entry for entry in entries if type(entry) is Stopped)
    correction = replace(stopped, round=stopped.round + 1, reason="a correction")
    record.add(correction)
    assert record.entries(work) == (*entries, correction)


def test_rule_28_what_was_read_cannot_change_the_record(record, work):
    entries = add_all(record, work)
    given = record.entries(work)
    assert isinstance(given, tuple) and all(isinstance(entry, Entry) for entry in given)
    assert record.entries(work) == entries


MEMBER_CHANGES = (
    "UPDATE record.member_entries SET by_name = 'x' WHERE client = :client",
    "UPDATE record.member_entries SET number = number + 100 WHERE client = :client",
    "DELETE FROM record.member_entries WHERE client = :client",
    "TRUNCATE record.member_entries",
    "MERGE INTO record.member_entries e USING (SELECT 1) f ON e.client = :client "
    "WHEN MATCHED THEN DELETE",
)


def add_about(member_record, member):
    entries = about_member(member)
    for entry in entries:
        member_record.add(entry)
    return entries


@pytest.mark.parametrize("role", ["running", "owner", None])
@pytest.mark.parametrize("statement", MEMBER_CHANGES)
def test_rule_28_the_database_refuses_to_change_or_remove_an_entry_about_a_member(
    database, member_record, member, role, statement
):
    entries = add_about(member_record, member)
    values = {"client": member.client} if ":client" in statement else {}
    with pytest.raises(DBAPIError), database.engine(role).begin() as connection:
        connection.execute(text(statement), values)
    assert member_record.entries(member) == entries


@pytest.mark.parametrize("statement", MEMBER_CHANGES)
def test_rule_28_the_owner_is_refused_by_the_trigger_on_entries_about_a_member(
    state, database, member_record, member, statement
):
    add_about(member_record, member)
    values = {"client": member.client} if ":client" in statement else {}
    with pytest.raises(DBAPIError) as refused, database.engine("owner").begin() as connection:
        connection.execute(text(statement), values)
    assert state(refused) == "23000"
    assert "only added to" in str(refused.value.orig)


@pytest.mark.parametrize("statement", MEMBER_CHANGES)
def test_rule_28_a_session_that_passes_over_triggers_is_refused_on_entries_about_a_member(
    database, member_record, member, statement
):
    entries = add_about(member_record, member)
    values = {"client": member.client} if ":client" in statement else {}
    with pytest.raises(DBAPIError, match="only added to"), database.engine().begin() as connection:
        connection.execute(text("SET LOCAL session_replication_role = replica"))
        connection.execute(text(statement), values)
    assert member_record.entries(member) == entries


def test_rule_28_a_conflict_about_a_member_changes_nothing(member_record, member):
    entries = add_about(member_record, member)
    with pytest.raises(ConflictError):
        member_record.add(replace(entries[0], happened="a correction"))
    assert member_record.entries(member) == entries


def test_rule_28_a_correction_about_a_member_is_a_new_entry(member_record, member):
    entries = add_about(member_record, member)
    first = reported_about(member)[0]
    correction = replace(first, fact=f"{first.fact}, corrected", happened="a correction")
    member_record.add(correction)
    assert member_record.entries(member) == (*entries, correction)


def test_rule_28_what_was_read_about_a_member_cannot_change_the_record(member_record, member):
    entries = add_about(member_record, member)
    given = member_record.entries(member)
    assert isinstance(given, tuple) and all(isinstance(entry, MemberEntry) for entry in given)
    assert member_record.entries(member) == entries
