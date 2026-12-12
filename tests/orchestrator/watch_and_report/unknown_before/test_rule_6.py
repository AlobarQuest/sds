"""Rule 6 and D-151, D-152, D-157 A on the conveyor: the Warden's close of work waiting at Watch and
report on a failed health read, with no rollback asked, is that stage's account. It's one `Closed`
entry saying the app failed its health check after the release, what SDS could say of the app
before the merge, that no revert was written, and that the release stays live, then each round
branch. The stage then deletes nothing it already deleted, reads nothing again, and the work ends
with no revert.

The account is written out here, so a test doesn't read it from the code it checks."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.stuck.conftest import close, deleted
from tests.orchestrator.watch_and_report.unknown_before.conftest import A_STATEMENT, failing, past
from tests.watch_and_report.conftest import COULDNT, FAILED

AFTER = "the app failed its health check after the release, and "
LIVE = "; no revert was written, and the release stays live"
UNKNOWN = f"{AFTER}SDS couldn't say whether it was failing before the merge{LIVE}"
ALREADY = f"{AFTER}it was already failing before the merge{LIVE}"


@pytest.mark.parametrize(
    ("before", "statement", "said"),
    [(COULDNT, (), UNKNOWN), (FAILED, (), ALREADY), (FAILED, A_STATEMENT, ALREADY)],
)
def test_rule_6_the_close_says_the_health_check_failed_and_the_release_stays_live(
    before, statement, said
):
    watching = failing(before, statement)
    flow = watching.flow
    flow.now = past(watching)

    assert close(watching) == STORED

    [closed] = flow.of(Closed)
    assert (closed.stage, closed.round) == (Stage.WATCH_AND_REPORT, 1)
    assert closed.account == f"{said}; {deleted(flow)}"


@pytest.mark.parametrize("before", [COULDNT, FAILED])
def test_rule_6_the_closed_work_ends_with_no_revert_and_no_read_again(before):
    watching = failing(before)
    flow = watching.flow
    flow.now = past(watching)
    assert close(watching) == STORED

    assert watching.run().kind is StepKind.FINISHED

    assert len(flow.of(Closed)) == 1
    assert len(watching.lines()) == 1
    assert watching.reverts_asked() == []
    assert len(watching.healths_asked()) == 1
    assert len(watching.reads_asked()) == 1
