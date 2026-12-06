"""Rule 21: work never waits silently, and a retry is safe. Work waiting at Verify for the client's
answer is past its limit after Verify's limit; work the client didn't accept is finished, so it
isn't; and running a step again after it finished adds nothing (D-132)."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.not_accepted.conftest import not_accepted

HOUR = timedelta(hours=1)
MOMENT = timedelta(microseconds=1)


def test_rule_21_work_waiting_for_the_answer_is_past_its_limit_after_verify_s(flow):
    assert flow.run().kind is StepKind.WAITING
    assert flow.orchestrator.past_limit(flow.work, flow.start + HOUR) is None
    past = flow.orchestrator.past_limit(flow.work, flow.start + HOUR + MOMENT)
    assert past is not None
    assert (past.stage, past.limit) == (Stage.VERIFY, HOUR)


def test_rule_21_work_the_client_did_not_accept_is_not_past_any_limit(flow):
    flow.run()
    not_accepted(flow)
    flow.run()
    assert flow.orchestrator.past_limit(flow.work, flow.start + 100 * HOUR) is None


def test_rule_21_running_a_step_again_after_the_work_finished_adds_nothing(flow):
    flow.run()
    not_accepted(flow)
    assert flow.run().kind is StepKind.FINISHED
    kept = list(flow.record.kept)
    flow.now = flow.now + HOUR
    assert [flow.step().kind for _ in range(3)] == [StepKind.FINISHED] * 3
    assert flow.record.kept == kept
