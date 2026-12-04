"""Rule 5 at Decide: the flow runs one way. An answer sent after Decide's line has no effect."""

from sds.intake.answers import Refusal
from sds.orchestrator.entries import Answer, Answered, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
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


def test_rule_5_a_refusal_kept_after_decides_line_changes_nothing(flow, deciding):
    """A refusal added by hand after the line, under another number, so the record keeps it."""
    deciding.to_decide()
    deciding.answer()
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    flow.record.add(deciding.answered(number=2, answer=Answer.REFUSE))
    assert len(flow.of(Answered)) == 2
    flow.step()
    assert [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE] == [line]
    assert APPROVED_BY.read(line.facts) is Approval.THE_CLIENT
    assert flow.visits()[-1] == (Stage.MAKE, 1)
