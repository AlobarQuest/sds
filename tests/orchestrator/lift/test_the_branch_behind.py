"""D-154, D-156: work whose app went back is held before its default branch follows it. Until the
branch holds the revert, the Warden's lift is refused by name and adds nothing, since the new round
would start on the failed release; once it does, the lift is taken. Work the Warden closed ends at
its lift, wherever the branch is, and so does work the client cancelled."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.lift_the_hold import CantLift, LiftArrival, lift_the_hold
from sds.orchestrator.stages import Stage
from tests.orchestrator.lift.conftest import lifts_of
from tests.orchestrator.watch_and_report.conftest import Watching


@pytest.fixture
def behind():
    """Work held at Watch and report whose revert hasn't been asked yet."""
    watching = Watching(deployed=True).fails_and_goes_back()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


@pytest.fixture
def lifts(checker, token):
    def sent(flow):
        arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
        return lift_the_hold(flow.record, checker, arrived)

    return sent


def test_a_lift_is_refused_until_the_default_branch_holds_the_revert(behind, lifts):
    flow = behind.flow
    kept = list(flow.record.kept)

    answer = lifts(flow)

    assert (answer.taken, answer.reason) == (
        Taken.REFUSED,
        f"{Refusal.CANT_LIFT.value}: {CantLift.BRANCH_BEHIND.value}",
    )
    assert flow.record.kept == kept
    assert behind.run().kind is StepKind.CHANGE_HELD
    assert lifts(flow) == STORED


@pytest.mark.parametrize("ending", [Closed, Cancelled])
def test_a_lift_of_ended_work_is_taken_wherever_the_branch_is(behind, lifts, ending):
    flow = behind.flow
    by = flow.warden if ending is Closed else flow.client
    flow.record.add(
        ending(work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=by, at=flow.now)
    )

    assert lifts(flow) == STORED
    assert len(lifts_of(flow)) == 1
