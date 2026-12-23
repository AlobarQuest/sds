"""Rule 35 on the conveyor: the Warden's stop outranks the retry. After the Warden's retry of a
stuck rollback, the stop holds Watch and report and adds nothing; once it's clear, the step
is asked again under its new name, and the work goes on to the hold (rule 9, rule 36). The stop
holds the Warden's close of stuck work too: nothing runs until it's clear."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    BEFORE_THE_HOLD,
    WAYS,
    close,
    goes_on,
    lift,
    retry,
    stuck_on_the,
)
from tests.watch_and_report.stuck.conftest import after_retry


@pytest.mark.parametrize("way", WAYS)
def test_rule_35_the_wardens_stop_holds_the_rollback_asked_again_after_the_retry(way):
    watching, name = stuck_on_the(way)
    goes_on(watching)
    flow = retry(watching)
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED

    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert flow.stop.asked[-1] is Stage.WATCH_AND_REPORT

    flow.stop.script = lambda stage: Switch.CLEAR
    if way in BEFORE_THE_HOLD:
        assert watching.run().kind is StepKind.CHANGE_HELD
    assert watching.run().kind is StepKind.CHANGE_HELD
    assert after_retry(name, 1) in [entry.call.name for entry in watching.calls()]


@pytest.mark.parametrize("way", WAYS)
def test_rule_35_the_wardens_stop_holds_the_close_of_stuck_work(way):
    """The close is kept, and nothing runs under the stop: the stage's deletes and its line wait,
    as for other closed work, until the stop is clear."""
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert close(watching) == STORED
    kept = list(flow.record.kept)
    asked = len(watching.github.placed)
    flow.stop.script = lambda stage: Switch.STOPPED

    assert flow.step().kind is StepKind.HELD
    assert flow.step().kind is StepKind.HELD

    assert flow.record.kept == kept
    assert len(watching.github.placed) == asked
    flow.stop.script = lambda stage: Switch.CLEAR
    if way in AFTER_THE_HOLD:
        lift(watching)
    assert watching.run().kind is StepKind.FINISHED
    assert len(watching.lines()) == 1
