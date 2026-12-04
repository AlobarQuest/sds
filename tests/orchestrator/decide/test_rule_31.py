"""Rule 31 at Decide: the done line comes only from the client's answer, tied to the fingerprint
of the stored version, and it says the approval is the client's."""

import pytest

from sds.decide.stage import NotTheStoredVersionError
from sds.identity_and_secrets.values import fingerprint_of
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answered, Called, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage


def decide_lines(flow):
    return [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]


def test_rule_31_the_line_comes_from_the_clients_answer_and_from_nothing_before_it(flow, deciding):
    deciding.to_decide()
    for _ in range(3):
        flow.step()
    assert decide_lines(flow) == []
    deciding.answer()
    assert flow.step().kind is StepKind.RAN
    [line] = decide_lines(flow)
    [answered] = flow.of(Answered)
    assert flow.record.kept.index(answered) < flow.record.kept.index(line)
    assert (line.outcome, APPROVED_BY.read(line.facts)) == (Outcome.DONE, Approval.THE_CLIENT)


def test_rule_31_the_line_names_the_version_it_approves_and_no_reason(flow, deciding):
    deciding.to_decide()
    flow.step()
    deciding.answer(reason="a reason the client gave")
    flow.step()
    [line] = decide_lines(flow)
    assert "proposal version 1" in line.line
    assert "a reason the client gave" not in line.line


def test_rule_31_the_call_to_the_client_is_of_a_person_at_the_client(flow, deciding):
    deciding.to_decide()
    flow.step()
    [called] = flow.of(Called)
    assert called.stage is Stage.DECIDE
    assert called.call.of is ActorKind.PERSON_AT_THE_CLIENT


@pytest.mark.parametrize("seen", ["", "another version"])
def test_rule_31_an_approval_with_a_fingerprint_not_the_stored_versions_is_refused(
    flow, deciding, seen
):
    deciding.to_decide()
    flow.record.add(deciding.answered(fingerprint=fingerprint_of(seen)))
    error = deciding.raised()
    assert isinstance(error, NotTheStoredVersionError)
    assert decide_lines(flow) == []
