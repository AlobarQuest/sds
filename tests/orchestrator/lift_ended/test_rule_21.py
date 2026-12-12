"""Rule 21, the Warden's lift of held work: a lift sent twice writes
one `Lifted`, and the second is refused as already lifted; steps run again after the lift delete
the round branch once and write one line."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.lift_the_hold import CantLift
from tests.orchestrator.lift.conftest import lifts_of
from tests.orchestrator.lift_ended.conftest import branch_of


def test_rule_21_a_lift_of_closed_held_work_sent_twice_writes_one_lifted(closed_held, flow, lift):
    assert lift() == STORED
    kept = list(flow.record.kept)
    again = lift()
    assert again.reason == f"{Refusal.CANT_LIFT.value}: {CantLift.LIFTED.value}"
    assert flow.record.kept == kept
    assert len(lifts_of(flow)) == 1


def test_rule_21_steps_run_again_after_the_lift_delete_once_and_write_one_line(
    closed_held, flow, lift
):
    lift()
    closed_held.run()
    kept = list(flow.record.kept)
    assert [flow.step().kind for _ in range(2)] == [StepKind.FINISHED, StepKind.FINISHED]
    assert flow.record.kept == kept
    deletes = [placed for placed in closed_held.github.placed if branch_of(flow) in placed.call.ask]
    assert len(deletes) == 1
    assert len(closed_held.lines()) == 1
