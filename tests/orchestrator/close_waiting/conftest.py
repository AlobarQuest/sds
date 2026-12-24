"""Work waiting at Watch and report past its time limit, on the conveyor, and the Warden's close of
it (D-149, D-152).

`waiting_on` takes `Watching`'s deployed work to Watch and report, deletes its round branch, and
answers the read until the work waits there: on another commit, with the last read still out, or on
a read that couldn't check in any of its tries. `close` and `retry` send the Warden's act at the
time given, past Watch and report's limit unless a test gives another.
"""

from datetime import timedelta

import pytest

from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import CouldntCheckError
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.watch_and_report.conftest import OTHER, Watching

__all__ = ["checker", "token"]

SECOND = timedelta(seconds=1)
WAITING_ON = ["another commit", "a read that couldn't check"]


def waiting_on(how):
    """Deployed work waiting at Watch and report `how`, with the flow's time past its limit."""
    watching = Watching(deployed=True)
    flow = watching.run_to_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    if how == "another commit":
        watching.reads = [OTHER]
        for kind in (StepKind.RAN, StepKind.REPLIED, StepKind.RAN, StepKind.WAITING):
            assert flow.step().kind is kind
        assert flow.step().kind is StepKind.WAITING
    else:
        watching.reads = [None] * TRIES
        for _ in range(TRIES):
            assert flow.step().kind is StepKind.RAN
            assert flow.step().kind is StepKind.REPLIED
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is CouldntCheckError
    flow.now = past_the_limit(watching)
    return watching


def past_the_limit(watching):
    """The first time past Watch and report's limit, counted from the work's arrival there."""
    return watching.arrival() + watching.flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND


@pytest.fixture
def close(checker, token):
    """Send the Warden's close of `watching`'s work, at its flow's time or the time given."""

    def send(watching, at=None):
        flow = watching.flow
        arrived = CloseArrival(flow.work, token, at or flow.now)
        return close_the_work(flow.record, checker, arrived, limits=flow.limits)

    return send


@pytest.fixture
def retry(checker, token):
    """Send the Warden's retry of `watching`'s work, at its flow's time."""

    def send(watching):
        flow = watching.flow
        arrived = RetryArrival(flow.work, token, flow.now, round=1)
        return retry_the_work(
            flow.record, checker, arrived, limits=flow.limits, draft_tries=flow.draft_tries
        )

    return send
