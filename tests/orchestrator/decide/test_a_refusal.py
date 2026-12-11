"""A refusal ends the work: after Decide's line, the work finishes at Watch and report, with no
station called, no stage after Decide run, and no acceptance asked for."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, Answer, Called
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("called_first", [True, False])
def test_refused_work_finishes_with_no_station_called_and_no_acceptance(
    flow, deciding, called_first
):
    deciding.to_decide()
    if called_first:
        flow.step()
    deciding.answer(Answer.REFUSE)
    flow.join_watch_and_report()
    placed = (list(flow.person.placed), list(flow.model.placed), list(flow.module.placed))
    called = flow.of(Called)
    steps = [flow.step().kind for _ in range(4)]
    assert steps == [StepKind.RAN, StepKind.MOVED, StepKind.RAN, StepKind.FINISHED]
    assert (flow.person.placed, flow.model.placed, flow.module.placed) == placed
    assert flow.of(Called) == called
    assert flow.of(Accepted) == [] and flow.of(AcceptedByCheck) == []
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    after_decide = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)
    assert [flow.stages[stage].given for stage in after_decide] == [[]] * len(after_decide)
