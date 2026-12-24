"""Work waiting at Verify: a read couldn't check in each of its tries, so Verify gave no line, and
the work has stood there past Verify's time limit (D-135 and D-145, read for Verify).

`waiting` takes `verifying`'s work there, on Verify's own stage, with the files read couldn't check
in every try, and sets the flow's time past Verify's limit. `retry` and `close` send the Warden's
act at the flow's time.
"""

from datetime import timedelta

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, reply
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Moved
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.verify.conftest import BASE, COMMIT, verifying

__all__ = ["checker", "token", "verifying"]

SECOND = timedelta(seconds=1)
COULDNT_READ = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="made up"))


def past_the_limit(flow):
    """The first time past Verify's limit, counted from the work's arrival there."""
    return flow.of(Moved)[-1].at + flow.limits.of(Stage.VERIFY) + SECOND


@pytest.fixture
def waiting(verifying):
    """`verifying`, its work waiting at Verify past its limit after the files read's tries."""
    verifying.read = COULDNT_READ
    verifying.to_the_check()
    verifying.through_the_tries()
    verifying.raised()
    verifying.flow.now = past_the_limit(verifying.flow)
    return verifying


@pytest.fixture
def retry(flow, checker, token):
    """Send the Warden's retry of the flow's work in round 1, at the flow's time."""
    return lambda: retry_the_work(
        flow.record,
        checker,
        RetryArrival(flow.work, token, flow.now, 1),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


@pytest.fixture
def close(flow, checker, token):
    """Send the Warden's close of the flow's work, at the flow's time."""
    return lambda: close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, flow.now), limits=flow.limits
    )
