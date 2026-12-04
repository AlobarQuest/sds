"""Rule 1 at Decide: no change without a decision. With no answer, a refusal, or an approval of
something other than the stored version, the work never reaches Make."""

import pytest

from sds.decide.stage import NotTheStoredVersionError
from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY
from sds.orchestrator.stages import Stage


def no_line_at_decide_and_no_make(flow):
    assert [e for e in flow.of(StageLine) if e.stage is Stage.DECIDE] == []
    assert Stage.MAKE not in [stage for stage, _ in flow.visits()]
    assert flow.stages[Stage.MAKE].given == []


def test_rule_1_with_no_answer_the_work_waits_at_decide(flow, deciding):
    deciding.to_decide()
    for _ in range(5):
        step = flow.step()
    assert step.kind is StepKind.WAITING
    no_line_at_decide_and_no_make(flow)


def test_rule_1_a_refusal_never_reaches_make(flow, deciding):
    deciding.to_decide()
    flow.step()
    deciding.answer(Answer.REFUSE)
    assert flow.run().kind is StepKind.FINISHED
    decide = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert [line.outcome for line in decide] == [Outcome.NOTHING_NEEDED]
    assert [line for line in flow.of(StageLine) if APPROVED_BY.name in dict(line.facts)] == []
    assert Stage.MAKE not in [stage for stage, _ in flow.visits()]
    assert flow.stages[Stage.MAKE].given == []


@pytest.mark.parametrize("kept_before_the_call", [True, False])
def test_rule_1_an_approval_of_another_fingerprint_never_reaches_make(
    flow, deciding, kept_before_the_call
):
    deciding.to_decide()
    if not kept_before_the_call:
        flow.step()
    flow.record.add(deciding.answered(fingerprint=fingerprint_of("another version")))
    assert isinstance(deciding.raised(), NotTheStoredVersionError)
    no_line_at_decide_and_no_make(flow)
