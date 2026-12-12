"""Held work the Warden closes inside Watch and report's limit (rule 36, HQ decision D-156):
`tests/orchestrator/lift/conftest.py`'s held work, in round 1, the Warden's lift, and the Warden's
close, sent through `close_the_work` at the flow's time, which is inside the limit.

`approved_by` is what Decide's line names as approving the work; a test that gives it a value holds
work that approval covered. The checker and the token name the Warden, for the close and the lift.
"""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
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
def close(flow, checker, token):
    """Send the Warden's close of the flow's work to its record, at the flow's time."""

    def sent():
        arrived = CloseArrival(work=flow.work, token=token, at=flow.now)
        return close_the_work(flow.record, checker, arrived, limits=flow.limits)

    return sent


@pytest.fixture
def closed_held(held, flow, close):
    """The held work, closed by the Warden inside Watch and report's limit, not lifted."""
    assert flow.now < held.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT)
    assert close() == STORED
    return held


def moves_after(flow, kept):
    """The moves added after the first `kept` entries."""
    return [entry for entry in flow.record.kept[kept:] if type(entry) is Moved]
