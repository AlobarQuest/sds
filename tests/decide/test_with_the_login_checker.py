"""The "add an answer" path with the real login token checker and the PostgreSQL record.

The made-up login service and its checker are `tests/identity_and_secrets/conftest.py`'s, and the
record's PostgreSQL setup is `tests/record/conftest.py`'s, each taken as it is. Here they take the
place of the area's own checker and token.
"""

import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer, Answered, ConflictError, Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.identity_and_secrets.conftest import (
    LOGIN,
    checker,
    keys_sender,
    login_service,
    outbound,
)
from tests.record.conftest import database, server

__all__ = ["checker", "database", "keys_sender", "login_service", "outbound", "server"]
WHO_LOGGED_IN = Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)


@pytest.fixture
def token(login_service):
    return login_service.token()


@pytest.fixture
def on_postgresql(at_decide, database):
    """The work, run in memory to Decide, with its entries copied to PostgreSQL in their order."""
    record = database.record()
    for entry in at_decide.record.kept:
        record.add(entry)
    return record


@pytest.fixture
def flow(flow):
    flow.work = f"work-{secrets.token_hex(6)}"
    return flow


def test_an_answer_names_the_person_the_login_checker_names(at_decide, answer):
    assert answer() == STORED
    [entry] = at_decide.of(Answered)
    assert entry.by == WHO_LOGGED_IN


def test_an_expired_token_is_refused_and_answers_nothing(at_decide, answer, arrival, login_service):
    expired = login_service.token(login_service.claims(exp=1))
    found = answer(arrival(token=expired))
    assert found.refusal is Refusal.LOGIN_REFUSED
    assert LoginRefusal.OUT_OF_ITS_TIME.value in found.reason
    assert at_decide.of(Answered) == []


def test_an_answer_is_stored_in_the_postgresql_record_with_the_read_back_fingerprint(
    at_decide, answer, on_postgresql
):
    assert answer(record=on_postgresql) == STORED
    entries = on_postgresql.entries(at_decide.work)
    [stored] = [entry for entry in entries if type(entry) is Proposed]
    [kept] = [entry for entry in entries if type(entry) is Answered]
    assert kept.fingerprint == fingerprint(stored.version) == fingerprint(VERSION)
    assert (kept.by, kept.answer, kept.number) == (WHO_LOGGED_IN, Answer.APPROVE, 1)


def test_two_different_answers_to_one_version_on_postgresql_leave_the_first(
    at_decide, answer, arrival, on_postgresql
):
    assert answer(arrival(answer=Answer.REFUSE, reason="not now"), record=on_postgresql) == STORED
    found = answer(arrival(answer=Answer.APPROVE), record=on_postgresql)
    assert found.refusal is Refusal.ANOTHER_ANSWER
    kept = [entry for entry in on_postgresql.entries(at_decide.work) if type(entry) is Answered]
    assert [(entry.answer, entry.reason) for entry in kept] == [(Answer.REFUSE, "not now")]


def test_the_record_refuses_a_second_answer_by_its_key_on_postgresql(at_decide, on_postgresql):
    """The key, not a read, keeps one answer to a version: the record refuses the second add."""
    first = Answered(
        work=at_decide.work,
        stage=Stage.DECIDE,
        round=1,
        by=WHO_LOGGED_IN,
        at=at_decide.now,
        number=1,
        fingerprint=fingerprint(VERSION),
        answer=Answer.APPROVE,
    )
    on_postgresql.add(first)
    with pytest.raises(ConflictError):
        on_postgresql.add(replace(first, answer=Answer.REFUSE))
    kept = [entry for entry in on_postgresql.entries(at_decide.work) if type(entry) is Answered]
    assert kept == [first]
