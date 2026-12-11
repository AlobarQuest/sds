"""Rule 6 and D-152: the Warden's close of work waiting at Watch and report is that stage's account.
Watch and report deletes nothing twice, reads nothing again, and adds its one line, naming each
round branch and what happened to it, with no read part; then the work is finished."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.close_waiting.conftest import WAITING_ON, waiting_on
from tests.orchestrator.ended_after_make.conftest import deleted


@pytest.mark.parametrize("how", WAITING_ON)
def test_rule_6_the_close_ends_the_work_with_watch_and_reports_one_line_naming_its_branch(
    how, close
):
    watching = waiting_on(how)
    flow = watching.flow
    reads = len(watching.reads_asked())
    assert close(watching) == STORED
    [closed] = flow.of(Closed)
    assert (closed.stage, closed.round) == (Stage.WATCH_AND_REPORT, 1)
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(flow))
    assert len(watching.reads_asked()) == reads
    assert len(watching.github.placed) == 1
