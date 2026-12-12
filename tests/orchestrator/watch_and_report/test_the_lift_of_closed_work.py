"""D-156 and D-152 on the conveyor, end to end, for held work the Warden closed: a failed health
read after the set time, the revert and its deploy, the hold, the Warden's close, past Watch and
report's limit or inside it, and the Warden's lift, each through the Warden's act. The work stays
held until the lift, and the alarm raises it as held. After the lift, Watch and report runs as
ended work, reads nothing again, writes its line, and the work finishes, never going round again
at Make; the alarm no longer raises it as held."""

import secrets
from datetime import timedelta

from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Condition, condition_of
from sds.intake.answers import STORED
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Held, Lifted, Moved
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import KnowsOneToken
from tests.orchestrator.ended_after_make.conftest import deleted
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def held_work():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def test_held_work_the_warden_closed_goes_through_the_lift_to_its_end_at_watch_and_report():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    flow = watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    [hold] = flow.of(Held)

    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    checker = KnowsOneToken(token)
    flow.now = watching.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
    closing = CloseArrival(flow.work, token, flow.now)
    assert close_the_work(flow.record, checker, closing, limits=flow.limits) == STORED
    [closed] = flow.of(Closed)
    step = flow.step()
    assert step.kind is StepKind.CHANGE_HELD
    assert condition_of(step) is Condition.HELD

    asked = len(watching.calls())
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
    assert lift_the_hold(flow.record, checker, arrived) == STORED
    [lifted] = flow.of(Lifted)
    assert (lifted.stage, lifted.round) == (Stage.WATCH_AND_REPORT, 1)

    steps = [flow.step() for _ in range(3)]
    assert [each.kind for each in steps] == [StepKind.RAN, StepKind.FINISHED, StepKind.FINISHED]
    assert all(condition_of(each) is not Condition.HELD for each in steps)
    [line] = watching.lines()
    assert (line.round, line.line) == (1, deleted(flow))
    assert len(watching.calls()) == asked
    assert not any(entry.stage is Stage.MAKE and entry.round == 2 for entry in flow.of(Moved))
    assert (flow.of(Held), flow.of(Closed)) == ([hold], [closed])


def test_held_work_the_warden_closed_inside_the_limit_goes_through_the_lift_to_its_end():
    watching = held_work()
    flow = watching.flow
    [hold] = flow.of(Held)
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    checker = KnowsOneToken(token)
    assert flow.now < watching.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT)
    assert (
        close_the_work(
            flow.record, checker, CloseArrival(flow.work, token, flow.now), limits=flow.limits
        )
        == STORED
    )
    [closed] = flow.of(Closed)
    steps = [flow.step() for _ in range(3)]
    assert all(step.kind is StepKind.CHANGE_HELD for step in steps)
    assert all(condition_of(step) is Condition.HELD for step in steps)
    assert watching.lines() == []

    asked = len(watching.calls())
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
    assert lift_the_hold(flow.record, checker, arrived) == STORED
    [lifted] = flow.of(Lifted)
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.round, line.line) == (1, deleted(flow))
    assert len(watching.calls()) == asked
    assert not any(entry.stage is Stage.MAKE and entry.round == 2 for entry in flow.of(Moved))
    assert (flow.of(Held), flow.of(Closed), flow.of(Lifted)) == ([hold], [closed], [lifted])
