"""Rule 21, the Warden's lift: a lift sent again is refused and adds nothing, so a lift retried
after a lost reply is safe, and a step run again after the lift moves the work once."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.lift_the_hold import CantLift
from tests.orchestrator.close.conftest import Spy
from tests.orchestrator.lift.conftest import lifts_of, made_round_two


def test_rule_21_a_lift_sent_again_is_refused_and_adds_nothing(flow, lift):
    assert lift() == STORED
    kept = list(flow.record.kept)
    again = lift()
    assert again.refusal is Refusal.CANT_LIFT
    assert again.reason == f"{Refusal.CANT_LIFT.value}: {CantLift.LIFTED.value}"
    assert flow.record.kept == kept
    assert len(lifts_of(flow)) == 1


def test_rule_21_a_lift_sent_again_after_the_move_is_refused_and_adds_nothing(flow, lift):
    lift()
    flow.step()
    kept = list(flow.record.kept)
    assert lift().refusal is Refusal.CANT_LIFT
    assert flow.record.kept == kept


def test_rule_21_a_step_run_again_after_the_lift_moves_the_work_once(flow, lift):
    lift()
    flow.step()
    flow.step()
    assert len(made_round_two(flow)) == 1


def test_rule_21_a_lift_the_record_took_already_is_stored_once(flow, lift):
    """Another of the same lift reached the record between this one's read and its add."""
    record = Spy(flow.record, before_add=lambda: lift())
    assert lift(record=record) == STORED
    assert len(lifts_of(flow)) == 1


def test_rule_21_a_lift_answered_after_the_work_moved_on_is_stored(flow, lift):
    """The conveyor moved the work on between this lift's add and its read after the add."""

    class MovesOnAfterTheAdd(Spy):
        def add(self, entry):
            super().add(entry)
            flow.step()

    assert lift(record=MovesOnAfterTheAdd(flow.record)) == STORED
    assert len(lifts_of(flow)) == 1
    assert len(made_round_two(flow)) == 1
