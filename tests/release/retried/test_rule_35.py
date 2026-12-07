"""Rule 35, for retried work: the Warden's stop outranks the retry, and nothing is added."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_retried_work(retrying, switch):
    flow = retrying.retry()
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: switch
    for _ in range(3):
        assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert len(flow.module.placed) == 1
