"""Rule 36 and D-157 A on the conveyor: a change rolled back after the Warden's retry of
unknown-before work is held. The step that reads the revert commit adds the `Held` entry, a step
run again adds nothing, and the work stays held at Watch and report until the Warden lifts it."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import failing, past, place_of
from tests.watch_and_report.conftest import REVERT_COMMIT


def test_rule_36_unknown_before_work_has_no_hold_before_the_retry():
    watching = failing()
    assert place_of(watching).held is None


def test_rule_36_the_change_rolled_back_after_the_retry_is_held_and_stays_held():
    watching = failing()
    flow = watching.flow
    flow.now = past(watching)
    assert wardens_retry(watching) == STORED
    assert watching.run().kind is StepKind.CHANGE_HELD
    kept = list(flow.record.kept)

    steps = [flow.step() for _ in range(2)]

    [hold] = flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, REVERT_COMMIT)
    assert place_of(watching).held_unlifted == hold
    assert all(step.kind is StepKind.CHANGE_HELD for step in steps)
    assert flow.record.kept == kept
    assert [line for line in flow.of(StageLine) if line.stage is Stage.WATCH_AND_REPORT] == []
