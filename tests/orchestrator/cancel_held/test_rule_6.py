"""Rule 6, the client's cancel from the hold (HQ decisions D-151, D-156): a cancel at Watch and
report is that stage's account, naming the commit the app runs and the revert the default branch
holds, and Watch and report's line in the held round is its own, written once. A cancel at Make of
the next round is Make's account, and Make gets no line in that round."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Cancelled, StageLine
from sds.orchestrator.stage_account import NOTHING_MADE
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.conftest import rolled_back


def lines_at(flow, stage, round):
    return [line for line in flow.of(StageLine) if (line.stage, line.round) == (stage, round)]


def test_rule_6_the_cancel_at_watch_and_report_is_its_account_and_it_gets_one_line(
    cancelled_held, flow, lift
):
    [cancelled] = flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.WATCH_AND_REPORT, 1)
    assert cancelled.account == rolled_back(flow)
    assert lines_at(flow, Stage.WATCH_AND_REPORT, 1) == []
    assert lift() == STORED
    cancelled_held.run()
    cancelled_held.run()
    assert len(lines_at(flow, Stage.WATCH_AND_REPORT, 1)) == 1


def test_rule_6_a_cancel_at_make_of_the_next_round_is_makes_account(at_make_again, flow, cancel):
    assert cancel() == STORED
    [cancelled] = flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.MAKE, 2)
    assert cancelled.account == NOTHING_MADE
    at_make_again.run()
    assert lines_at(flow, Stage.MAKE, 2) == []
    assert len(lines_at(flow, Stage.WATCH_AND_REPORT, 2)) == 1
