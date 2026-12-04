"""Rule 7 at Decide: no directive approves work the client asked for (HQ decision D-118), so Decide
asks the client even when the member has a directive, and never reads what covers. Once the client
has answered work that came in because something happened, after Decide's call, their answer
decides it, and no directive overrides it."""

import pytest

from sds.decide.stage import DecideStage
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Called, Outcome, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.decide.conftest import (
    KIND,
    KINDS,
    OTHER_KIND,
    THE_MEMBER,
    FailsIfRead,
    FailsIfReadAfterTheAnswer,
    Reads,
    directive,
    known,
)


def test_rule_7_a_request_is_asked_of_the_client_and_what_covers_is_never_read(flow, deciding):
    flow.stages[Stage.DECIDE] = DecideStage(kinds=KINDS, reads=FailsIfRead())
    deciding.to_decide()
    assert flow.step().kind is StepKind.RAN
    assert [entry.stage for entry in flow.of(Called)][-1] is Stage.DECIDE
    assert flow.step().kind is StepKind.WAITING
    deciding.answer()
    assert flow.step().kind is StepKind.RAN
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert "the client approved" in line.line


@pytest.mark.parametrize("said", Answer)
def test_rule_7_after_the_clients_answer_what_covers_is_never_read(happening, said):
    flow = happening.to_the_call()
    flow.stages[Stage.DECIDE] = DecideStage(kinds=KINDS, reads=FailsIfReadAfterTheAnswer())
    assert happening.answer(said) == STORED
    assert flow.step().kind is StepKind.RAN
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert line.line.startswith(f"the client {said.value}")


def test_rule_7_a_directive_that_covers_after_the_call_doesnt_override_the_clients_refusal(
    happening,
):
    reads = Reads((THE_MEMBER, known([directive(OTHER_KIND)])))
    flow = happening.to_the_call(reads)
    reads.answer = (THE_MEMBER, known([directive()], house_rules={7: {KIND}}))
    assert happening.answer(Answer.REFUSE) == STORED
    assert flow.step().kind is StepKind.RAN
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert len(reads.asked) == 1
