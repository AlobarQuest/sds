"""Held work the Warden closed, and the Warden's lift of its hold (rule 36, HQ decision D-156):
`tests/orchestrator/lift/conftest.py`'s held work, in round 1, closed through `close_the_work` past
Watch and report's limit, with the flow's time moved there.

The client's cancel of held work is refused, since Release started, and the record takes no cancel
at Watch and report, so held work the client cancelled is built by hand on where the work stands,
in `tests/orchestrator/lift/test_lift_the_hold.py`, and isn't on the conveyor here.
"""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.lift.conftest import flow, held, lift

__all__ = ["checker", "flow", "held", "lift", "token"]


@pytest.fixture
def closed_held(held, flow, checker, token):
    """The held work, closed by the Warden, with the flow's time past Watch and report's limit."""
    past = held.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
    flow.now = past
    arrived = CloseArrival(flow.work, token, past)
    assert close_the_work(flow.record, checker, arrived, limits=flow.limits) == STORED
    return held


def moves_to_make(flow):
    return [entry for entry in flow.of(Moved) if entry.stage is Stage.MAKE and entry.round > 1]


def branch_of(flow):
    return round_branch(flow.work, 1)
