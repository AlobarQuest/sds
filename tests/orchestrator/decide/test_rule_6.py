"""Rule 6 at Decide: work that reaches Make has a done line at Decide that names what approved it,
and here that's the client."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage


def test_rule_6_the_done_line_at_decide_names_the_client(flow, deciding):
    deciding.to_decide()
    flow.step()
    assert deciding.answer() == STORED
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert line.outcome is Outcome.DONE
    assert APPROVED_BY.read(line.facts) is Approval.THE_CLIENT


def test_rule_6_the_work_reaches_make_only_after_the_done_line(flow, deciding):
    deciding.to_decide()
    flow.step()
    deciding.answer()
    flow.step()
    flow.step()
    kept = flow.record.kept
    line = next(
        n for n, e in enumerate(kept) if isinstance(e, StageLine) and e.stage is Stage.DECIDE
    )
    make = next(n for n, e in enumerate(kept) if isinstance(e, Moved) and e.stage is Stage.MAKE)
    assert line < make
    assert flow.visits()[-1] == (Stage.MAKE, 1)
