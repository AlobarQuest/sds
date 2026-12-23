"""D-156 on the conveyor, end to end: a failed health read after the set time, the app back on the
commit before the merge, the hold, the revert, the Warden's lift, and the step that sends the work
round again at Make, in the next round, on the default branch with the revert. The lift goes through
the Warden's act, and the work goes on through Make and Verify of the new round to the client's
acceptance."""

import secrets

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Lifted, Moved
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import BASE


def test_a_failed_health_read_goes_through_the_hold_and_the_lift_to_make_in_the_next_round():
    watching = Watching(deployed=True).fails_and_goes_back()
    flow = watching.flow
    assert watching.rolls_back().kind is StepKind.CHANGE_HELD
    [hold] = flow.of(Held)
    assert hold.commit == BASE

    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
    assert lift_the_hold(flow.record, KnowsOneToken(token), arrived) == STORED
    [lifted] = flow.of(Lifted)
    assert (lifted.stage, lifted.round) == (Stage.WATCH_AND_REPORT, 1)

    assert flow.step().kind is StepKind.MOVED
    assert flow.of(Moved)[-1].stage is Stage.MAKE
    assert flow.of(Moved)[-1].round == 2

    step = flow.run()
    assert step.kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    assert flow.of(Held) == [hold]
