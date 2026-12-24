"""Work waiting at Release: a call at Release in this round has its reply, nothing raised the work
as stuck, and the work has stood there past Release's time limit (HQ decisions D-144 and D-145).

The call and its reply are added by hand, as the stuck work's are, so these tests don't need
Release's stage; `test_on_release.py` runs Release's own stage. The retry and the close are sent
with the flow's time limits, at the flow's time unless a test gives another.
"""

from datetime import timedelta

import pytest

from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Moved
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.stuck.conftest import add_refusal

__all__ = ["checker", "token"]

SECOND = timedelta(seconds=1)
# The reply the waiting work's call has: not the stuck fixture's call name.
REPLIED = "write-the-candidate"


def arrived_at_release(flow):
    return flow.of(Moved)[-1].at


def past_the_limit(flow):
    """The first time past Release's limit, counted from the work's arrival there."""
    return arrived_at_release(flow) + flow.limits.of(Stage.RELEASE) + SECOND


@pytest.fixture
def waiting(flow):
    """Take the flow's work to Release, add a call there and its reply, and set the flow's time
    past Release's limit. `late=False` leaves the time within it."""

    def add(call_name=REPLIED, late=True):
        flow.run_to(Stage.RELEASE)
        add_refusal(flow, call_name, flow.visits()[-1][1])
        if late:
            flow.now = past_the_limit(flow)
        return flow

    return add


@pytest.fixture
def retry(flow, checker, token):
    """Send the Warden's retry of the flow's work in round 1, or the round given, at the flow's time
    or the time given."""
    return lambda at=None, round=1: retry_the_work(
        flow.record,
        checker,
        RetryArrival(flow.work, token, at or flow.now, round),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


@pytest.fixture
def close(flow, checker, token):
    """Send the Warden's close of the flow's work, at the flow's time or the time given."""
    return lambda at=None: close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, at or flow.now), limits=flow.limits
    )
