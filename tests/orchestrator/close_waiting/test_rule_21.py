"""Rule 21 and D-152: after the Warden's close of work waiting at Watch and report, no read is made
and a read still out isn't asked again, and running a step again does no harm. A delete that
couldn't check in any of its tries still raises by name after the close, and the work stays past its
limit as an alert."""

import pytest

from sds.intake.answers import STORED
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import CouldntCheckError
from tests.orchestrator.close_waiting.conftest import WAITING_ON, past_the_limit, waiting_on
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching


@pytest.mark.parametrize("how", WAITING_ON)
def test_rule_21_after_the_close_no_read_is_made_or_asked_again(how, close):
    watching = waiting_on(how)
    flow = watching.flow
    asked = list(watching.running.placed)
    reads = len(watching.reads_asked())
    watching.reads = [COMMIT] * 3
    close(watching)
    assert flow.step().kind is StepKind.RAN
    assert watching.running.placed == asked
    assert len(watching.reads_asked()) == reads


@pytest.mark.parametrize("how", WAITING_ON)
def test_rule_21_a_step_run_again_after_the_close_does_no_harm(how, close):
    watching = waiting_on(how)
    flow = watching.flow
    close(watching)
    assert watching.run().kind is StepKind.FINISHED
    kept = list(flow.record.kept)
    for _ in range(2):
        assert flow.step().kind is StepKind.FINISHED
    assert flow.record.kept == kept
    assert flow.orchestrator.past_limit(flow.work, flow.now) is None


def test_rule_21_a_delete_that_couldnt_check_still_raises_after_the_close_and_alerts(close):
    watching = Watching(deployed=True)
    flow = watching.run_to_watch_and_report()
    watching.deletes[round_branch(flow.work_name(), 1)] = (BranchDelete.COULDNT_CHECK, None)
    for _ in range(TRIES):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    flow.now = past_the_limit(watching)
    assert close(watching) == STORED
    kept = list(flow.record.kept)
    for _ in range(2):
        with pytest.raises(StageRaisedError) as raised:
            flow.step()
        assert type(raised.value.__cause__) is CouldntCheckError
    assert flow.record.kept == kept
    assert watching.lines() == []
    past = flow.orchestrator.past_limit(flow.work, flow.now)
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT
