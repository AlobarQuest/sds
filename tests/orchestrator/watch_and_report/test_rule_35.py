"""Rule 35 on the conveyor: the Warden's stop holds Watch and report, before its first call and
between its delete and its read, and nothing is added while it holds."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching


@pytest.mark.parametrize("steps", [0, 2], ids=["before the delete", "before the read"])
def test_rule_35_the_wardens_stop_holds_watch_and_report(steps):
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    flow = watching.run_to_watch_and_report()
    for _ in range(steps):
        flow.step()
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED
    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert flow.stop.asked[-1] is Stage.WATCH_AND_REPORT
    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.FINISHED
