"""A work at Decide with proposal version 1 stored, a login checker that knows one token, and an
answer as it arrives.

The flow is `tests/orchestrator/conftest.py`'s, taken as it is. `test_with_the_login_checker.py`
takes the real checker and the record's PostgreSQL setup in place of this checker and token.
"""

import secrets
from dataclasses import replace

import pytest

from sds.decide.add_an_answer import AnswerArrival, add_an_answer
from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal as AnswerRefusal
from sds.intake.answers import Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer, Proposed, Requested
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION
from tests.orchestrator.conftest import Flow

WHO_ANSWERED = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-the-area-makes-up")


class KnowsOneToken:
    """Names the person for its one token, and refuses any other as not the service's."""

    def __init__(self, token):
        self.token = token

    def check(self, token):
        if token == self.token:
            return TokenAnswer(Checked.WHO_IT_IS, actor=WHO_ANSWERED)
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


def cant_answer(answer, why):
    """The path's answer is a refusal because the client can't answer, for `why`."""
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is AnswerRefusal.CANT_ANSWER
    assert why.value in answer.reason


def requested(flow):
    return Requested(
        work=flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.client,
        at=flow.start,
        text="Add a page that lists the open invoices.",
        client="client-1",
        member="member-1",
    )


def proposed(flow, number=1, version=VERSION):
    return Proposed(
        work=flow.work,
        stage=Stage.PROPOSE,
        round=1,
        by=flow.model_actor,
        at=flow.start,
        number=number,
        version=version,
    )


def to_decide(flow):
    """The work, asked for, stands at Decide with proposal version 1 stored, before Decide runs."""
    flow.record.add(requested(flow))
    flow.run_to(Stage.PROPOSE)
    flow.record.add(proposed(flow))
    flow.run_to(Stage.DECIDE)
    return flow


@pytest.fixture
def flow():
    return Flow()


@pytest.fixture
def at_decide(flow):
    return to_decide(flow)


@pytest.fixture
def token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return KnowsOneToken(token)


@pytest.fixture
def arrival(flow, token):
    """An approval of the flow's version 1, with a token the checker accepts, and any field
    changed."""
    arrived = AnswerArrival(
        work=flow.work,
        number=1,
        fingerprint=fingerprint(VERSION),
        answer=Answer.APPROVE,
        token=token,
        at=flow.now,
    )
    return lambda **changes: replace(arrived, **changes)


@pytest.fixture
def answer(flow, checker, arrival):
    """Send an answer to the flow's record: the one that `arrival` makes, or the one given."""
    return lambda arrived=None, record=None: add_an_answer(
        record or flow.record, checker, arrived or arrival()
    )
