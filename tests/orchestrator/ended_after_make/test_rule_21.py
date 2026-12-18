"""Rule 21 for work closed or cancelled after Make: a step can be run again without harm, and work
at Watch and report is held to Watch and report's time limit, so a delete that couldn't check after
the tries alerts."""

from datetime import timedelta

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import CouldntCheckError
from tests.orchestrator.conftest import InMemoryRecord
from tests.orchestrator.ended_after_make.conftest import after, ended_at, lines_at
from tests.orchestrator.watch_and_report.conftest import Watching


class FailsTheMoveOnce(InMemoryRecord):
    """Raises on the first move to Watch and report, as a record that went away would."""

    def __init__(self):
        super().__init__()
        self.failed = False

    def keep(self, entry):
        moving = isinstance(entry, Moved) and entry.stage is Stage.WATCH_AND_REPORT
        if moving and not self.failed:
            self.failed = True
            raise OSError("the database went away")
        super().keep(entry)


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_a_step_that_failed_after_its_lines_is_run_again_without_harm(how):
    watching = Watching()
    flow = watching.flow
    record = FailsTheMoveOnce()
    record.kept = list(flow.record.kept)
    flow.record = record
    ended_at(Stage.MAKE, how, watching)
    with pytest.raises(OSError):
        flow.step()
    assert flow.step().kind is StepKind.MOVED
    for later in after(Stage.MAKE):
        assert len(lines_at(flow, later)) == 1
    assert watching.run().kind is StepKind.FINISHED


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_finished_work_runs_again_without_adding(how):
    watching = ended_at(Stage.VERIFY, how)
    flow = watching.flow
    watching.run()
    kept = list(flow.record.kept)
    for _ in range(2):
        assert flow.step().kind is StepKind.FINISHED
    assert flow.record.kept == kept


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_a_delete_that_couldnt_check_after_the_tries_alerts_past_the_limit(how):
    watching = ended_at(Stage.MAKE, how)
    flow = watching.flow
    watching.deletes = {round_branch(flow.work_name(), 1): (BranchDelete.COULDNT_CHECK, None)}
    assert flow.step().kind is StepKind.MOVED
    for _ in range(TRIES):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.REPLIED
    with pytest.raises(StageRaisedError) as raised:
        flow.step()
    assert type(raised.value.__cause__) is CouldntCheckError
    assert watching.lines() == []
    limit = flow.limits.of(Stage.WATCH_AND_REPORT)
    assert flow.orchestrator.past_limit(flow.work, watching.arrival() + limit) is None
    past = flow.orchestrator.past_limit(
        flow.work, watching.arrival() + limit + timedelta(seconds=1)
    )
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_21_ended_work_not_yet_moved_on_isnt_past_a_limit(how):
    watching = ended_at(Stage.MAKE, how)
    flow = watching.flow
    later = flow.now + flow.limits.of(Stage.MAKE) * 10
    assert flow.orchestrator.past_limit(flow.work, later) is None
