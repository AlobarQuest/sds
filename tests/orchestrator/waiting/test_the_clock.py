"""Where Release's time limit counts from after the Warden retries waiting work.

Today a retry of waiting work restarts nothing: only a retry that answers a stuck entry does
(D-135). Whether a retry of waiting work restarts the limit is HQ decision D-146, open with the
Warden; this test pins today's behaviour, so a change to it is made on purpose.
"""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Retried
from tests.orchestrator.retry.conftest import place_of
from tests.orchestrator.waiting.conftest import arrived_at_release


def test_a_retry_of_waiting_work_leaves_it_past_its_limit(flow, waiting, retry):
    """D-146 is open: if the Warden answers that the retry restarts the limit, this test changes."""
    waiting()
    assert retry() == STORED
    assert len(flow.of(Retried)) == 1
    assert place_of(flow).limit_counts_from == arrived_at_release(flow)
    late = flow.orchestrator.past_limit(flow.work, flow.now)
    assert late is not None
    assert late.since == arrived_at_release(flow)
