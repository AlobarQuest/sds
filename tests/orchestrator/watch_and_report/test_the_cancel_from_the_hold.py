"""D-156 on the conveyor, end to end, for the client's cancel from the hold: a failed health read
after the set time, the revert and its deploy, the hold, and the client's cancel through the
"cancel my work" path, which answers as a written cancel. The work stays held, with the held step's
alert, until the Warden's lift; then Watch and report runs as ended work, deleting the round
branch, to the end. And the client's cancel at Make of the round the lift starts, which ends the
work as a cancel after Make does, with its round branches deleted."""

import secrets

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Held, Lifted, Moved
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.close.conftest import KnowsOneToken as WardensChecker
from tests.orchestrator.ended_after_make.conftest import deleted
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def made_up_token():
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


def held_work():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads = [COMMIT, REVERT_COMMIT]
    watching.healths = [PASSED, FAILED]
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def cancel(flow):
    token = made_up_token()
    arrived = CancelArrival(work=flow.work, token=token, at=flow.now)
    return cancel_my_work(flow.record, ClientsChecker(token), arrived)


def lift(flow):
    token = made_up_token()
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
    return lift_the_hold(flow.record, WardensChecker(token), arrived)


def test_the_clients_cancel_from_the_hold_waits_held_until_the_lift_then_ends():
    watching = held_work()
    flow = watching.flow
    [hold] = flow.of(Held)

    assert cancel(flow) == STORED
    [cancelled] = flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.WATCH_AND_REPORT, 1)

    kept = list(flow.record.kept)
    steps = [flow.step() for _ in range(2)]
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept

    assert lift(flow) == STORED
    [lifted] = flow.of(Lifted)
    assert (lifted.stage, lifted.round) == (Stage.WATCH_AND_REPORT, 1)

    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert (line.round, line.line) == (1, deleted(flow))
    assert not any(move.stage is Stage.MAKE and move.round > 1 for move in flow.of(Moved))


def test_the_clients_cancel_at_make_after_the_lift_ends_the_work_with_its_branches_deleted():
    watching = held_work()
    flow = watching.flow
    assert lift(flow) == STORED
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 2)

    assert cancel(flow) == STORED
    [cancelled] = flow.of(Cancelled)
    assert (cancelled.stage, cancelled.round) == (Stage.MAKE, 2)

    assert watching.run().kind is StepKind.FINISHED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 2)
    [*_, line] = watching.lines()
    assert line.round == 2
    assert deleted(flow) in line.line
