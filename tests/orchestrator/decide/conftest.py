"""Decide joined to the conveyor beside Propose: the real stages, a made-up model that drafts, a
person station with no reply yet, and the client's answers through the "add an answer" path.

The flow is `tests/orchestrator/conftest.py`'s, and the draft and the request are
`tests/orchestrator/propose/conftest.py`'s, each taken as it is. The login checker is this
directory's own: `make check`'s cut-down copies keep this area's conftests and leave out
`tests/decide/`.
"""

import secrets
from dataclasses import replace

import pytest

from sds.decide.add_an_answer import AnswerArrival, add_an_answer
from sds.decide.stage import DecideStage
from sds.identity_and_secrets.login_tokens import Checked, Refusal, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Answer, Answered, Proposed
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.propose.stage import ProposeStage
from tests.orchestrator.propose.conftest import reply, requested

WHO_ANSWERED = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-the-area-makes-up")


class KnowsOneToken:
    """Names the person for its one token, and refuses any other as not the service's."""

    def __init__(self, token):
        self.token = token

    def check(self, token):
        if token == self.token:
            return TokenAnswer(Checked.WHO_IT_IS, actor=WHO_ANSWERED)
        return TokenAnswer(Checked.REFUSED, refusal=Refusal.NOT_SIGNED_BY_THE_SERVICE)


class Deciding:
    """The flow, with the client's token made when the test runs, so no file holds it."""

    def __init__(self, flow):
        self.flow = flow
        self.token = SecretValue(f"made-up-{secrets.token_hex(16)}")
        self.checker = KnowsOneToken(self.token)

    def to_decide(self):
        """Step until the work stands at Decide, before Decide's stage runs."""
        self.flow.run_to(Stage.DECIDE)
        return self.flow

    def stored(self):
        entries = self.flow.record.entries(self.flow.work)
        [proposed] = [entry for entry in entries if type(entry) is Proposed]
        return proposed

    def answer(self, answer=Answer.APPROVE, **changed):
        """Send the client's answer to the stored version through the path."""
        stored = self.stored()
        arrived = AnswerArrival(
            work=self.flow.work,
            number=stored.number,
            fingerprint=fingerprint(stored.version),
            answer=answer,
            token=self.token,
            at=self.flow.now,
        )
        return add_an_answer(self.flow.record, self.checker, replace(arrived, **changed))

    def answered(self, **changed):
        """The client's approval of the stored version, as an entry built by hand."""
        stored = self.stored()
        entry = Answered(
            work=self.flow.work,
            stage=Stage.DECIDE,
            round=stored.round,
            by=WHO_ANSWERED,
            at=self.flow.now,
            number=stored.number,
            fingerprint=fingerprint(stored.version),
            answer=Answer.APPROVE,
        )
        return replace(entry, **changed)

    def raised(self):
        """The error Decide's stage raised in place of an outcome, from the next step."""
        with pytest.raises(StageRaisedError) as raised:
            self.flow.step()
        return raised.value.__cause__


@pytest.fixture
def deciding(flow):
    """Join the real Propose and Decide stages, add the work's request, have the model reply with a
    draft that makes a proposal version, and have the person station give no reply yet."""
    flow.stages[Stage.PROPOSE] = ProposeStage()
    flow.stages[Stage.DECIDE] = DecideStage()
    flow.record.add(requested(flow))
    said = reply()
    flow.model.script = lambda placed: Reply(by=flow.model_actor, data=said)
    flow.person.script = lambda placed: None
    return Deciding(flow)
