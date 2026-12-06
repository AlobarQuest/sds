"""What a cancel added after the client didn't accept a round does, pinned as it is (D-132 leaves
`_ended` unchanged).

Before the step that ends the work, the work hasn't moved to Release or a later stage, so a cancel
at Verify counts, and the work is cancelled. Once the work has moved to Watch and report, that move
starts Release's part of the flow, so a cancel added then doesn't count, and the work stays
finished.
"""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage
from tests.orchestrator.not_accepted.conftest import later_lines, not_accepted


def cancel(flow):
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.VERIFY, round=1, by=flow.client, at=flow.now)
    )


def test_a_cancel_before_the_work_ends_counts(flow):
    flow.run()
    not_accepted(flow)
    cancel(flow)
    assert flow.run().kind is StepKind.CANCELLED
    assert later_lines(flow) == []
    assert flow.visits()[-1] == (Stage.VERIFY, 1)


def test_a_cancel_after_the_work_ended_does_not_count(flow):
    flow.run()
    not_accepted(flow)
    assert flow.run().kind is StepKind.FINISHED
    cancel(flow)
    assert flow.step().kind is StepKind.FINISHED
