"""Rule 35 and D-157 A on the conveyor: the Warden's stop outranks the retry. After the Warden's
retry of unknown-before work, the stop holds Watch and report: the rollback isn't asked and nothing
is added. Once the stop is clear, the rollback goes on to the hold."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import failing, past


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_under_the_stop_the_rollback_after_the_retry_asks_nothing(switch):
    watching = failing()
    flow = watching.flow
    flow.now = past(watching)
    assert wardens_retry(watching) == STORED
    kept = list(flow.record.kept)
    placed = len(watching.github.placed)
    flow.stop.script = lambda stage: switch

    steps = [flow.step() for _ in range(2)]

    assert all(step.kind is StepKind.HELD for step in steps)
    assert flow.stop.asked[-1] is Stage.WATCH_AND_REPORT
    assert flow.record.kept == kept
    assert len(watching.github.placed) == placed
    assert watching.reverts_asked() == []

    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.CHANGE_HELD
