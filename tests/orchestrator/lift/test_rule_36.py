"""Rule 36, the Warden's lift (HQ decision D-156): held work is tried again only after the Warden
lifts the hold. Before the lift, every step answers held and asks nothing; after it, the next step
moves the work to Make in the next round, by the instance, and no Release runs in between."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Held, Lifted, Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.lift.conftest import made_round_two


def test_rule_36_held_work_asks_nothing_until_the_warden_lifts_the_hold(flow):
    kept = list(flow.record.kept)
    steps = [flow.step() for _ in range(3)]
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept


def test_rule_36_after_the_lift_the_next_step_moves_the_work_to_make_in_the_next_round(flow, lift):
    assert lift() == STORED
    step = flow.step()
    assert step.kind is StepKind.MOVED
    [moved] = made_round_two(flow)
    assert moved.by == flow.instance
    assert flow.of(Moved)[-1] == moved


def test_rule_36_no_release_runs_and_no_call_is_placed_between_the_hold_and_make(flow, lift):
    hold_at = next(n for n, entry in enumerate(flow.record.kept) if isinstance(entry, Held))
    lift()
    flow.step()
    after = flow.record.kept[hold_at + 1 :]
    assert [type(entry) for entry in after] == [Lifted, Moved]
    assert not any(isinstance(entry, Called) for entry in after)
    assert [entry.stage for entry in after] == [Stage.WATCH_AND_REPORT, Stage.MAKE]
