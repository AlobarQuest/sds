"""Held work the client cancels from the hold (rule 36, HQ decision D-156):
`tests/orchestrator/lift/conftest.py`'s held work, in round 1, the Warden's lift, and the client's
cancel, sent through `cancel_my_work` with `tests/orchestrator/cancel/conftest.py`'s checker, which
names a person at the client for its one token.

`approved_by` is what Decide's line names as approving the work; a test that gives it a value holds
work that approval covered. `checker` and `token` are the lift's, which name the Warden.
"""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.lift.conftest import checker, flow, held_work, lift, token

__all__ = ["checker", "flow", "lift", "token"]


@pytest.fixture
def approved_by():
    """None: the scripted Decide's default facts say what approved the work."""
    return None


@pytest.fixture
def held(approved_by):
    return held_work(approved_by)


@pytest.fixture
def clients_token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.fixture
def cancel(flow, clients_token):
    """Send the client's cancel of the flow's work to its record, or to the record given, with a
    checker that names a person at the client, or the one given."""

    def sent(record=None, by=None):
        arrived = CancelArrival(work=flow.work, token=clients_token, at=flow.now)
        return cancel_my_work(record or flow.record, by or ClientsChecker(clients_token), arrived)

    return sent


@pytest.fixture
def cancelled_held(held, cancel):
    """The held work, cancelled by the client from the hold, not lifted."""
    assert cancel() == STORED
    return held


@pytest.fixture
def at_make_again(held, flow, lift):
    """The held work, lifted, and moved to Make in round 2 by the next step, before Make runs."""
    assert lift() == STORED
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    return held


def moves_after(flow, kept):
    """The moves added after the first `kept` entries."""
    return [entry for entry in flow.record.kept[kept:] if type(entry) is Moved]
