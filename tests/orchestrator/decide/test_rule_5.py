"""Rule 5 at Decide: the flow runs one way. An answer sent after Decide's line has no effect."""

from sds.intake.answers import Refusal
from sds.orchestrator.entries import Answer, Answered, Outcome, StageLine
from sds.orchestrator.stages import Stage


def test_rule_5_an_answer_after_decides_line_is_refused_and_changes_nothing(flow, deciding):
    deciding.to_decide()
    deciding.answer()
    flow.step()
    found = deciding.answer(Answer.REFUSE)
    assert found.refusal is Refusal.ANOTHER_ANSWER
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert line.outcome is Outcome.DONE
    assert [entry.answer for entry in flow.of(Answered)] == [Answer.APPROVE]
    assert flow.visits()[-1] == (Stage.MAKE, 1)

