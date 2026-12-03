"""A work at a stage, a login checker that knows one token, and a cancel as it arrives.

Everything here is the orchestrator area's own, so the area's tests can run without another area's.
`test_with_the_login_checker.py` takes the real checker and the record's PostgreSQL setup in place
of these.
"""

import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work

WHO_CANCELLED = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-the-area-makes-up")


class KnowsOneToken:
    """Names the person for its one token, and refuses any other as not the service's."""

    def __init__(self, token):
        self.token = token

    def check(self, token):
        if token == self.token:
            return TokenAnswer(Checked.WHO_IT_IS, actor=WHO_CANCELLED)
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


@pytest.fixture
def token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return KnowsOneToken(token)


@pytest.fixture
def arrival(flow, token):
    """A cancel of the flow's work, with a token the checker accepts, and any field changed."""
    arrived = CancelArrival(work=flow.work, token=token, at=flow.now)
    return lambda **changes: replace(arrived, **changes)


@pytest.fixture
def cancel(flow, checker, arrival):
    """Send a cancel to the flow's record: the one that `arrival` makes, or the one given."""
    return lambda arrived=None, record=None: cancel_my_work(
        record or flow.record, checker, arrived or arrival()
    )
