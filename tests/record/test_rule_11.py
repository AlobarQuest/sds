"""Rule 11, the record's part: a row names its actor and the actor's kind, and one path adds.

That holds for entries about a work and for entries about a member.
"""

import ast
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import sds
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import ConflictError
from sds.record.samples import about_member, every_kind, reported_about

LISTED = text(
    "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'entries_by_kind_is_known'"
)


@pytest.mark.parametrize("missing", ["by_kind", "by_name"])
def test_rule_11_the_database_refuses_a_row_without_its_actor(
    state, database, insert, work, missing
):
    for role in ("running", "owner"):
        with pytest.raises(DBAPIError) as refused, database.engine(role).begin() as connection:
            insert(connection, work, **{missing: None})
        assert state(refused) == "23502"
    assert database.rows(work) == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"by_kind": "a person"},
        {"by_kind": "the workshop"},
        {"by_kind": ""},
        {"by_kind": "AN INSTANCE"},
        {"by_name": ""},
        {"by_name": " \t\n"},
    ],
)
def test_rule_11_the_database_refuses_a_wrong_actor(state, database, insert, work, wrong):
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        insert(connection, work, **wrong)
    assert state(refused) == "23514"
    assert database.rows(work) == []


@pytest.mark.parametrize("kind", ActorKind)
def test_rule_11_the_database_takes_each_of_the_five(database, insert, work, kind):
    with database.engine("running").begin() as connection:
        insert(connection, work, by_kind=kind.value)
    assert len(database.rows(work)) == 1


def test_rule_11_the_databases_list_is_the_codes_list(database):
    with database.engine("owner").connect() as connection:
        listed = connection.execute(LISTED).scalar_one()
    assert sorted(listed.split("'")[1::2]) == sorted(kind.value for kind in ActorKind)


@pytest.mark.parametrize("number", range(len(every_kind("any"))))
def test_rule_11_who_acted_is_read_back(database, record, work, number):
    entries = every_kind(work)[: number + 1]
    for entry in entries:
        record.add(entry)
    assert record.entries(work)[number].by == entries[number].by


def test_rule_11_the_kept_actor_is_the_first_to_act(record, work):
    """A repeat by someone else isn't a repeat: it's another entry at the same key."""
    first = every_kind(work)[0]
    record.add(first)
    other = replace(first, by=replace(first.by, name="another instance"))
    with pytest.raises(Exception, match="another Moved"):
        record.add(other)
    assert [entry.by for entry in record.entries(work)] == [first.by]


def adds(path):
    """Every place in a file that inserts with SQLAlchemy, or that holds an INSERT statement."""
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("sqlalchemy"):
            yield from (a.name for a in node.names if a.name in ("insert", "bulk_insert"))
        if isinstance(node, ast.Attribute) and node.attr == "insert":
            yield node.attr
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "insert into" in " ".join(node.value.lower().split()):
                yield node.value


def test_rule_11_one_function_adds():
    source = Path(sds.__file__ or "").parent
    found = [
        path.relative_to(source).as_posix() for path in source.rglob("*.py") for _ in adds(path)
    ]
    assert found == ["record/postgres_record.py"]


MEMBER_LISTED = text(
    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
    "WHERE conname = 'member_entries_by_kind_is_known'"
)


@pytest.mark.parametrize("missing", ["by_kind", "by_name"])
def test_rule_11_the_database_refuses_an_entry_about_a_member_without_its_actor(
    state, database, insert_member, member, missing
):
    for role in ("running", "owner"):
        with pytest.raises(DBAPIError) as refused, database.engine(role).begin() as connection:
            insert_member(connection, member, **{missing: None})
        assert state(refused) == "23502"
    assert database.member_rows(member) == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"by_kind": "a person"},
        {"by_kind": ""},
        {"by_kind": "A MODULE"},
        {"by_name": ""},
        {"by_name": " \t\n"},
    ],
)
def test_rule_11_the_database_refuses_a_wrong_actor_about_a_member(
    state, database, insert_member, member, wrong
):
    with pytest.raises(DBAPIError) as refused, database.engine("running").begin() as connection:
        insert_member(connection, member, **wrong)
    assert state(refused) == "23514"
    assert database.member_rows(member) == []


@pytest.mark.parametrize("kind", ActorKind)
def test_rule_11_the_database_takes_each_of_the_five_about_a_member(
    database, insert_member, member, kind
):
    with database.engine("running").begin() as connection:
        insert_member(connection, member, by_kind=kind.value)
    assert len(database.member_rows(member)) == 1


def test_rule_11_the_databases_list_for_members_is_the_codes_list(database):
    with database.engine("owner").connect() as connection:
        listed = connection.execute(MEMBER_LISTED).scalar_one()
    assert sorted(listed.split("'")[1::2]) == sorted(kind.value for kind in ActorKind)


def test_rule_11_who_reported_each_fact_is_read_back(member_record, member):
    entries = about_member(member)
    for entry in entries:
        member_record.add(entry)
    assert [entry.by for entry in member_record.entries(member)] == [e.by for e in entries]


def test_rule_11_the_kept_reporter_is_the_first_to_report(member_record, member):
    first = reported_about(member)[0]
    member_record.add(first)
    other = replace(first, by=replace(first.by, name="another module"))
    with pytest.raises(ConflictError, match="another Reported"):
        member_record.add(other)
    assert [entry.by for entry in member_record.entries(member)] == [first.by]
