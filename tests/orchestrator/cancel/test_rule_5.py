"""Rule 5, the "cancel my work" path's part: no cancel once Release has started."""

from sds.intake.answers import Refusal
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage


def test_rule_5_the_path_refuses_a_cancel_once_release_has_started(flow, cancel):
    flow.run_to(Stage.RELEASE)
    answer = cancel()
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.RELEASE_STARTED.value in answer.reason
    assert flow.of(Cancelled) == []


def test_rule_5_the_path_refuses_a_cancel_of_finished_work(flow, cancel):
    flow.run_accepted()
    answer = cancel()
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.FINISHED.value in answer.reason
    assert flow.of(Cancelled) == []
