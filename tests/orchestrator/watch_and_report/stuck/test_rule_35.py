"""Rule 35 on the conveyor: the Warden's stop outranks the retry. After the Warden's retry of a
refused rollback, the stop holds Watch and report and adds nothing; once it's clear, the rollback
is asked again under its new name, and the work goes on to the hold (rule 9, rule 36). The stop
holds the Warden's close of stuck work too: nothing runs until it's clear."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.watch_and_report.stuck.conftest import WAYS, close, retry, stuck_on_the
from tests.watch_and_report.stuck.conftest import after_retry


def test_rule_35_the_wardens_stop_holds_the_rollback_asked_again_after_the_retry():
    watching, _ = stuck_on_the("revert")
    flow = retry(watching)
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: Switch.STOPPED

    assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert flow.stop.asked[-1] is Stage.WATCH_AND_REPORT

    flow.stop.script = lambda stage: Switch.CLEAR
    assert watching.run().kind is StepKind.CHANGE_HELD
    names = [entry.call.name for entry in watching.calls()]
    assert names[-5:] == [
        REVERT,
        *(after_retry(name, 1) for name in (REVERT, REVERT_HEAD, REVERT_DEPLOY, REVERT_READ)),
    ]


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
    assert watching.run().kind is StepKind.FINISHED
    assert len(watching.lines()) == 1
