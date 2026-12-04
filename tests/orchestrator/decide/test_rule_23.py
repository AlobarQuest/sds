"""Rule 23 at Decide: a refusal's line names the proposal version and its fingerprint, the record's
screen keeps it, and no entry but the answer itself holds the answer's reason."""

import secrets

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Answered, StageLine
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.secret_screen import screen


def test_rule_23_the_refusal_line_with_its_fingerprint_is_kept_by_the_screen(flow, deciding):
    deciding.to_decide()
    deciding.answer(Answer.REFUSE)
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert str(fingerprint(deciding.stored().version)) in line.line
    screen(line)


def test_rule_23_no_entry_but_the_answer_holds_the_answers_reason(flow, deciding):
    reason = f"a-reason-made-when-the-test-runs-{secrets.token_hex(8)}"
    deciding.to_decide()
    flow.step()
    deciding.answer(Answer.REFUSE, reason=reason)
    assert flow.run().kind is StepKind.FINISHED
    [answered] = flow.of(Answered)
    assert answered.reason == reason
    holding = [entry for entry in flow.record.kept if reason in repr(entry)]
    assert holding == [answered]
