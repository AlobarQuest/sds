"""Rule 6, D-151, D-152, and D-156 change 4 on the conveyor: the Warden's close of work held with
nothing rolled back is Watch and report's account. It names the failed health read, that nothing was
rolled back because a revert doesn't undo the setting the release changed, and that the app is still
running the failed release, then each round branch. After the lift, the stage deletes the round
branch, reads nothing again, and its line is the work's last.

The account is written out here, so a test doesn't read it from the code it checks."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.nothing_rolled_back.conftest import held_as_is, lift
from tests.orchestrator.watch_and_report.stuck.conftest import close, deleted
from tests.orchestrator.watch_and_report.unknown_before.conftest import past
from tests.watch_and_report.conftest import COULDNT, PASSED

NOTHING_ROLLED_BACK = (
    "the app failed its health check after the release, and the release changed a setting, which a "
    "revert doesn't undo, so nothing was rolled back; the app is still running the failed release"
)


@pytest.mark.parametrize("before", [PASSED, COULDNT], ids=["not failing before", "unknown before"])
@pytest.mark.parametrize("later", [False, True], ids=["inside the limit", "past the limit"])
def test_rule_6_the_close_names_the_failed_health_read_and_that_nothing_was_rolled_back(
    before, later
):
    watching = held_as_is(before)
    flow = watching.flow
    if later:
        flow.now = past(watching)

    assert close(watching) == STORED

    [closed] = flow.of(Closed)
    assert (closed.stage, closed.round) == (Stage.WATCH_AND_REPORT, 1)
    assert closed.account == f"{NOTHING_ROLLED_BACK}; {deleted(flow)}"


def test_rule_6_after_the_close_and_the_lift_the_stage_gives_its_line():
    watching = held_as_is()
    assert close(watching) == STORED
    assert lift(watching) == STORED

    assert watching.run().kind is StepKind.FINISHED

    [line] = watching.lines()
    assert line.round == 1
    assert len(watching.flow.of(Closed)) == 1
