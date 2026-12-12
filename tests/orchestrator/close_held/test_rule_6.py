"""Rule 6, the Warden's close of held work inside the limit (HQ decisions D-151, D-156): the close
is Watch and report's account, naming the revert commit the app runs, as a close past the limit
is, and Watch and report's line in the held round is its own, written once after the lift."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed, StageLine
from sds.orchestrator.stage_account import READ
from sds.orchestrator.stages import Stage
from tests.watch_and_report.conftest import REVERT_COMMIT


def lines_at(flow, stage, round):
    return [line for line in flow.of(StageLine) if (line.stage, line.round) == (stage, round)]


def test_rule_6_the_close_of_held_work_is_its_account_and_it_gets_one_line(closed_held, flow, lift):
    [closed] = flow.of(Closed)
    assert (closed.stage, closed.round) == (Stage.WATCH_AND_REPORT, 1)
    assert closed.account == READ.format(commit=REVERT_COMMIT)
    assert lines_at(flow, Stage.WATCH_AND_REPORT, 1) == []
    assert lift() == STORED
    closed_held.run()
    closed_held.run()
    assert len(lines_at(flow, Stage.WATCH_AND_REPORT, 1)) == 1
