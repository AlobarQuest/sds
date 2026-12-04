"""Rule 6 at Decide, for work that came in because something happened: work that reaches Make has
Decide's done line, which names what approved it."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from tests.orchestrator.decide.conftest import THE_MEMBER, Reads, directive, known


def test_rule_6_covered_work_goes_on_to_make_with_decides_done_line(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive()]))))
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 1)
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert (line.outcome, APPROVED_BY.read(line.facts)) == (Outcome.DONE, Approval.A_DIRECTIVE)


def test_rule_6_the_clients_approval_after_the_call_goes_on_to_make_naming_the_client(happening):
    flow = happening.to_the_call()
    assert happening.answer() == STORED
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 1)
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert (line.outcome, APPROVED_BY.read(line.facts)) == (Outcome.DONE, Approval.THE_CLIENT)
    assert "the client approved proposal version 1" in line.line
