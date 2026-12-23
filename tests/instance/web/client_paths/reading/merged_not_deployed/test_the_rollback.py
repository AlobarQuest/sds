"""The read route's place gives the commit the app runs while its default branch catches up with a
rollback, and null before the app is back, once the branch holds the revert, and once the Warden
lifted the hold. A close or a cancel doesn't change it, as it doesn't end the wait of the member's
other work (rule 36)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Lifted
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import BASE, CHECKS_FAILED

FIELD = "runs_while_the_branch_catches_up"


def said_of(watching):
    return place_in_the_reply(watching.flow.record.entries(watching.flow.work))[FIELD]


def test_it_gives_the_commit_from_the_hold_until_the_branch_holds_the_revert():
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.run_to_watch_and_report()
    assert said_of(watching) is None
    assert watching.run().kind is StepKind.CHANGE_HELD
    assert said_of(watching) == BASE
    assert watching.run().kind is StepKind.CHANGE_HELD
    assert said_of(watching) is None


@pytest.mark.parametrize("ending", [Closed, Cancelled])
def test_it_gives_the_commit_on_ended_work_until_the_wardens_lift(ending):
    watching = Watching(deployed=True).fails_and_goes_back()
    watching.checks = [CHECKS_FAILED]
    assert watching.rolls_back().kind is StepKind.STUCK
    assert said_of(watching) == BASE
    flow = watching.flow
    by = flow.warden if ending is Closed else flow.client
    here = {"work": flow.work, "stage": Stage.WATCH_AND_REPORT, "round": 1, "at": flow.now}
    flow.record.add(ending(by=by, **here))
    assert said_of(watching) == BASE
    flow.record.add(Lifted(by=flow.warden, **here))
    assert said_of(watching) is None
