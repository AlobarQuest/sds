"""Work someone asked for, waiting at Verify in round 1 for the client's acceptance, on the
orchestrator tests' conveyor; a login checker that knows one token; and an acceptance as it arrives.

`CASES` sets a flow up for each case the path refuses, or can't check, so the module's tests and the
route's tests judge the same ones. f1's helpers are imported, not copied. `UNJUDGED` and `seed` add
to a record, entry by entry, each case `next_move` refuses before the client's acceptance.
"""

import secrets
from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Moved, Outcome, StageLine, Stopped
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door, RebuiltChange
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance
from tests.decide.conftest import KnowsOneToken
from tests.orchestrator.branch_moved.conftest import release_fails_once_with_the_fact
from tests.orchestrator.conftest import Flow
from tests.orchestrator.not_accepted.conftest import something_happened, verify_waits_on_a_call
from tests.orchestrator.same_change.conftest import scripted_rebuild

COULDNT_READ = "couldn't read"


class Spy:
    """A record that names each call. `first` runs before an add, to add what the conveyor or
    another answer would."""

    def __init__(self, record, first=None):
        self.record = record
        self.calls = []
        self.first = first

    def entries(self, work):
        self.calls.append("entries")
        return self.record.entries(work)

    def add(self, entry):
        self.calls.append("add")
        if self.first is not None:
            self.first()
        self.record.add(entry)


class Names:
    """A login checker that names one actor for any token."""

    def __init__(self, actor):
        self.actor = actor

    def check(self, _token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=self.actor)


class RaisesOnRead:
    """A record that raises when it's read or added to, so a test sees whether either happened."""

    def entries(self, work):
        raise AssertionError("the record was read")

    def add(self, entry):
        raise AssertionError("the record was added to")


def waits(flow):
    assert flow.run().kind is StepKind.WAITING
    return flow


def _ended_by(kind, by):
    def setup(flow):
        waits(flow)
        at_verify = {"work": flow.work, "stage": Stage.VERIFY, "round": 1}
        if kind is Stopped:
            entry = Stopped(**at_verify, by=by(flow), at=flow.now, reason="a stop")
        else:
            entry = kind(**at_verify, by=by(flow), at=flow.now)
        flow.record.add(entry)

    return setup


def _happened(flow):
    something_happened(flow)
    assert flow.run().kind is StepKind.FINISHED


def _finished(flow):
    flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    assert flow.run().kind is StepKind.FINISHED


def _not_waiting(flow):
    verify_waits_on_a_call(flow)
    flow.run()


def _answered(flow):
    waits(flow)
    flow.accept()


def _door_unread(flow):
    flow.stages[Stage.INTAKE].default_facts = False
    assert flow.run().kind is StepKind.REFUSED


def _rebuilt_unsaid(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    assert flow.run().kind is StepKind.REFUSED


def _the_same_change(flow):
    """Verify's line in round 2 says the change is the same, and no step has read it: the next one
    moves the work to Release."""
    scripted_rebuild(flow, RebuiltChange.THE_SAME)


# Each case: how the flow is set up, the round the acceptance names, and its answer.
CASES = {
    CantAccept.NOT_ASKED_FOR: (_happened, 1, Acceptance.ACCEPT),
    CantAccept.STOPPED: (_ended_by(Stopped, lambda flow: flow.instance), 1, Acceptance.ACCEPT),
    CantAccept.CANCELLED: (_ended_by(Cancelled, lambda flow: flow.client), 1, Acceptance.ACCEPT),
    CantAccept.CLOSED: (_ended_by(Closed, lambda flow: flow.warden), 1, Acceptance.ACCEPT),
    CantAccept.FINISHED: (_finished, 1, Acceptance.ACCEPT),
    CantAccept.NOT_WAITING: (_not_waiting, 1, Acceptance.ACCEPT),
    CantAccept.NOT_THIS_ROUND: (waits, 2, Acceptance.ACCEPT),
    CantAccept.ANSWERED: (_answered, 1, Acceptance.NOT_ACCEPT),
    CantAccept.ACCEPTED_AS_THE_SAME_CHANGE: (_the_same_change, 2, Acceptance.ACCEPT),
    CantAccept.REBUILT_CHANGE_UNSAID: (_rebuilt_unsaid, 2, Acceptance.ACCEPT),
    COULDNT_READ: (_door_unread, 1, Acceptance.ACCEPT),
}


ASKED = (DOOR.said(Door.SOMEONE_ASKED),)
APPROVED = (APPROVED_BY.said(Approval.THE_CLIENT),)
# Each stage up to Verify, in round 1: its outcome and facts, or None for no line.
WAITS = {
    Stage.INTAKE: (Outcome.DONE, ASKED),
    Stage.PROPOSE: (Outcome.DONE, ()),
    Stage.DECIDE: (Outcome.DONE, APPROVED),
    Stage.MAKE: (Outcome.DONE, ()),
    Stage.VERIFY: (Outcome.DONE, ()),
}
# Each case, by its name in `MESSAGES` (`tests/orchestrator/accepting/conftest.py`), as the stages
# it changes.
UNJUDGED = {
    "no done line at Decide": {Stage.DECIDE: None},
    "a candidate and nothing checked": {Stage.VERIFY: (Outcome.NOTHING_NEEDED, ())},
    "approval unread": {Stage.DECIDE: (Outcome.DONE, ())},
}


def seed(flow, changed):
    """Add a move to each stage up to Verify, and each stage's line, as `changed` alters them."""
    at = {"work": flow.work, "round": 1, "by": flow.instance, "at": flow.now}
    for stage, said in (WAITS | changed).items():
        flow.record.add(Moved(stage=stage, **at))
        if said is not None:
            outcome, facts = said
            flow.record.add(
                StageLine(stage=stage, outcome=outcome, line="a line", facts=facts, **at)
            )


def is_cant_accept(found, why):
    """The path's answer refuses the acceptance because the client can't give it, for `why`."""
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.CANT_ACCEPT
    assert why.value in found.reason


@pytest.fixture
def flow():
    flow = Flow()
    flow.work = f"work-{secrets.token_hex(6)}"
    return flow


@pytest.fixture
def waiting(flow):
    return waits(flow)


@pytest.fixture
def token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.fixture
def checker(token):
    return KnowsOneToken(token)


@pytest.fixture
def arrival(flow, token):
    """An acceptance of the flow's round 1, with a token the checker accepts, and any field
    changed."""
    arrived = AcceptanceArrival(
        work=flow.work, round=1, answer=Acceptance.ACCEPT, token=token, at=flow.now
    )
    return lambda **changes: replace(arrived, **changes)


@pytest.fixture
def accept(flow, checker, arrival):
    """Send an acceptance to the flow's record: the one that `arrival` makes, with any field
    changed, or to the record given."""
    return lambda record=None, **changes: add_an_acceptance(
        record or flow.record, checker, arrival(**changes)
    )
