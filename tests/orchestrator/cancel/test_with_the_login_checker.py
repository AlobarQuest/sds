"""The "cancel my work" path with the real login token checker and the PostgreSQL record.

The made-up login service and its checker are `tests/identity_and_secrets/conftest.py`'s, and the
record's PostgreSQL setup is `tests/record/conftest.py`'s, each taken as it is. Here they take the
place of the area's own checker and token.
"""

import secrets

import pytest

from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Moved
from sds.orchestrator.stages import Stage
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


def test_a_cancel_names_the_person_the_login_checker_names(flow, cancel):
    flow.run_to(Stage.MAKE)
    assert cancel() == STORED
    [entry] = flow.of(Cancelled)
    assert entry.by == WHO_LOGGED_IN


def test_an_expired_token_is_refused_and_cancels_nothing(flow, cancel, arrival, login_service):
    flow.run_to(Stage.MAKE)
    expired = login_service.token(login_service.claims(exp=1))
    answer = cancel(arrival(token=expired))
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert LoginRefusal.OUT_OF_ITS_TIME.value in answer.reason
    assert flow.of(Cancelled) == []


def test_a_cancel_is_stored_in_the_postgresql_record(flow, cancel, arrival, database):
    """The work is run in memory, and its entries are copied to PostgreSQL in their order."""
    flow.work = f"work-{secrets.token_hex(6)}"
    flow.run_to(Stage.MAKE)
    record = database.record()
    for entry in flow.record.kept:
        record.add(entry)
    assert cancel(arrival(work=flow.work), record=record) == STORED
    [*_, kept] = record.entries(flow.work)
    assert type(kept) is Cancelled
    assert (kept.stage, kept.by) == (Stage.MAKE, WHO_LOGGED_IN)
    flow.record = record
    assert flow.step().kind is StepKind.MOVED
    [*_, moved] = record.entries(flow.work)
    assert (type(moved), moved.stage) == (Moved, Stage.WATCH_AND_REPORT)
