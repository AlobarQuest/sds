"""A request that came to the Warden, a login checker that knows one token and names the Warden for
it, and a close as it arrives.

Everything here is the orchestrator area's own, so the area's tests can run without another area's.
"""

import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, Closed
from sds.orchestrator.stages import Stage

WHO_CLOSED = Actor(ActorKind.WARDEN, "a-warden-the-area-makes-up")


class KnowsOneToken:
    """Names the Warden for its one token, and refuses any other as not the service's."""

    def __init__(self, token, who=WHO_CLOSED):
        self.token = token
        self.who = who

    def check(self, token):
        if token == self.token:
            return TokenAnswer(Checked.WHO_IT_IS, actor=self.who)
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


class Says:
    """A checker that gives one answer, whatever the token."""

    def __init__(self, answer):
        self.answer = answer

    def check(self, token):
        return self.answer


class Spy:
    """A record that counts each call. `before_add` runs before the path's add, as another act
    that wins the race would."""

    def __init__(self, record, before_add=None):
        self.record = record
        self.calls = []
        self.before_add = before_add

    def entries(self, work):
        self.calls.append("entries")
        return self.record.entries(work)

    def add(self, entry):
        self.calls.append("add")
        if self.before_add is not None:
            self.before_add()
        self.record.add(entry)


class Failing:
    """A record whose `on` call raises."""

    def __init__(self, record, on):
        self.record, self.on = record, on

    def entries(self, work):
        if self.on == "entries":
            raise OSError("the database went away")
        return self.record.entries(work)

    def add(self, entry):
        raise OSError("the database went away")


def came_to_the_warden(flow, case=CaseForTheWarden.TOO_BIG):
    """Take the flow's work to Propose, and add the entry that says it came to the Warden there."""
    flow.run_to(Stage.PROPOSE)
    entry = CameToTheWarden(
        work=flow.work,
        stage=Stage.PROPOSE,
        round=1,
        by=flow.module_actor,
        at=flow.now,
        case=case,
    )
    flow.record.add(entry)
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    return entry


def closed(flow, by=WHO_CLOSED, stage=Stage.PROPOSE):
    return Closed(work=flow.work, stage=stage, round=1, by=by, at=flow.now)


@pytest.fixture
def came(flow):
    return came_to_the_warden(flow)


@pytest.fixture
def token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return KnowsOneToken(token)


@pytest.fixture
def arrival(flow, token):
    """A close of the flow's work, with a token the checker accepts, and any field changed."""
    arrived = CloseArrival(work=flow.work, token=token, at=flow.now)
    return lambda **changes: replace(arrived, **changes)


@pytest.fixture
def close(flow, checker, arrival):
    """Send a close to the flow's record: the one that `arrival` makes, or the one given."""
    return lambda arrived=None, record=None, by=None: close_the_work(
        record or flow.record, by or checker, arrived or arrival(), limits=flow.limits
    )
