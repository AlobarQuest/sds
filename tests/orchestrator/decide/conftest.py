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
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import Directive, KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Answer, Answered, Called, Outcome, Proposed
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import asks_the_client_at_decide
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion, fingerprint
from sds.propose.stage import ProposeStage
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.orchestrator.propose.conftest import CLIENT, MEMBER, reply, requested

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


# Made-up kinds of change: which kinds SDS's code declares isn't settled.
KIND = KindOfChange("a-kind-the-area-makes-up")
OTHER_KIND = KindOfChange("another-kind-the-area-makes-up")
KINDS = frozenset({KIND, OTHER_KIND})
THE_MEMBER = Member(MEMBER, Client(CLIENT, "an-identification-the-area-makes-up"))


def directive(kind=KIND, member=THE_MEMBER):
    return Directive(member, kind.name, Declared("kind of change", KINDS))


def known(directives=(), house_rules=None, turned_off=()):
    """What's known of the member: every house rule covers no kind, unless `house_rules` gives one
    its kinds by number."""
    kinds = {rule.number: frozenset() for rule in HOUSE_RULES} | (house_rules or {})
    return Known(directives=tuple(directives), house_rule_kinds=kinds, turned_off=tuple(turned_off))


class Reads:
    """Gives back `answer` for any names, and keeps the names it was asked for."""

    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def read(self, client, member):
        self.asked.append((client, member))
        return self.answer


class FailsIfRead:
    def read(self, client, member):
        pytest.fail("Decide read what's known for work the client asked for")


class FailsIfReadAfterTheAnswer:
    def read(self, client, member):
        pytest.fail("Decide read what's known after the client's answer")


class Happening:
    """Work that came in because something happened: a scripted Intake says the door, a scripted
    Propose is done, and the module's proposal version is added at Propose by hand."""

    def __init__(self, flow):
        self.flow = flow
        self.client = Deciding(flow)

    def version(self, by=None, kind=KIND.name):
        """The module's proposal version, or one by `by`, which holds `kind`."""
        flow = self.flow
        return Proposed(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=by or flow.module_actor,
            at=flow.now,
            number=1,
            version=ProposalVersion(
                restatement="Apply the update the module reported.",
                what_would_change="One dependency's version.",
                may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "uv.lock"),)),
                client=CLIENT,
                member=MEMBER,
                what_the_client_sees="Nothing changes for the client.",
                kind=kind,
            ),
        )

    def to_decide(self, reads=None, kinds=KINDS, proposed=None):
        """Join Decide with `kinds` and `reads`, or its own reader when there's none, and step until
        the work stands at Decide."""
        flow = self.flow
        joined = {} if reads is None else {"reads": reads}
        flow.stages[Stage.DECIDE] = DecideStage(kinds=kinds, **joined)
        flow.run_to(Stage.PROPOSE)
        flow.record.add(proposed or self.version())
        flow.run_to(Stage.DECIDE)
        return flow

    def to_the_call(self, reads=None):
        """Step until Decide has called the client, with `reads` or one that covers nothing."""
        flow = self.to_decide(reads or Reads((THE_MEMBER, known([directive(OTHER_KIND)]))))
        flow.step()
        [called] = [entry for entry in flow.of(Called) if entry.stage is Stage.DECIDE]
        assert asks_the_client_at_decide(called)
        return flow

    def answer(self, answer=Answer.APPROVE):
        """Send the client's answer to the stored version through the path."""
        return self.client.answer(answer)

    def stored(self):
        [proposed] = self.flow.of(Proposed)
        return proposed

    def answered(self):
        """A person at the client's approval of the stored version, built by hand."""
        stored = self.stored()
        return Answered(
            work=self.flow.work,
            stage=Stage.DECIDE,
            round=stored.round,
            by=WHO_ANSWERED,
            at=self.flow.now,
            number=stored.number,
            fingerprint=fingerprint(stored.version),
            answer=Answer.APPROVE,
        )

    def raised(self):
        with pytest.raises(StageRaisedError) as raised:
            self.flow.step()
        return raised.value.__cause__


@pytest.fixture
def happening(flow):
    """Have Intake say the door "something happened", and the person station give no reply yet."""
    flow.person.script = lambda placed: None
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "it came in", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
    )
    return Happening(flow)
