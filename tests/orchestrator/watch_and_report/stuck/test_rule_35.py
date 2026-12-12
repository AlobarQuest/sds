"""Rule 35 on the conveyor: the Warden's stop outranks the retry. After the Warden's retry of a
refused rollback, the stop holds Watch and report and adds nothing; once it's clear, the rollback
is asked again under its new name, and the work goes on to the hold (rule 9, rule 36)."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD, REVERT_READ
from tests.orchestrator.watch_and_report.stuck.conftest import retry, stuck_on_the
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
