"""Rule 36, the Warden's lift of held work (HQ decision D-156): it's
never tried again. Before the lift, every step answers held and asks nothing; after it, the steps
run Watch and report as ended work (D-152), which reads nothing again and writes its line, and
the work finishes. No move to Make is ever written."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Held
from tests.orchestrator.lift_ended.conftest import moves_to_make
from tests.orchestrator.watch_and_report.conftest import ended_line


def test_rule_36_closed_held_work_asks_nothing_until_the_warden_lifts_the_hold(closed_held, flow):
    kept = list(flow.record.kept)
    steps = [flow.step() for _ in range(3)]
    [hold] = flow.of(Held)
    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept


def test_rule_36_after_the_lift_watch_and_report_runs_as_ended_work_and_the_work_finishes(
    closed_held, flow, lift
):
    assert lift() == STORED
    lifted_at = len(flow.record.kept)
    assert closed_held.run().kind is StepKind.FINISHED
    [line] = closed_held.lines()
    assert line.line == ended_line(flow)
    assert line.round == 1
    assert not any(isinstance(entry, Called) for entry in flow.record.kept[lifted_at:])
    assert moves_to_make(flow) == []
