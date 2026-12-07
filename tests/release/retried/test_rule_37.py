"""Rule 37, for retried work: the Warden's retry isn't a failed round, so the round and the model's
budget don't move."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage


def test_rule_37_a_retry_leaves_the_round_and_the_models_count(retrying):
    before = retrying.place()
    flow = retrying.retry()
    flow.step()
    flow.step()
    assert flow.step().kind is StepKind.STUCK
    after = retrying.place()
    assert (after.stage, after.round) == (Stage.RELEASE, before.round)
    assert (after.model_calls, after.cost) == (before.model_calls, before.cost)
    assert [round for stage, round in flow.visits() if stage is Stage.MAKE] == [1]
