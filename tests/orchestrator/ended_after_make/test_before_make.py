"""D-148 covers work that reached Make. A close or a cancel before Make still ends the work where it
stands, at once: no later line, no move, and no time limit."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import ended_at

BEFORE_MAKE = [
    (Stage.PROPOSE, "closed", StepKind.CLOSED),
    (Stage.PROPOSE, "cancelled", StepKind.CANCELLED),
    (Stage.DECIDE, "cancelled", StepKind.CANCELLED),
]


@pytest.mark.parametrize(
    ("stage", "how", "kind"), BEFORE_MAKE, ids=[f"{h} at {s.value}" for s, h, _ in BEFORE_MAKE]
)
def test_a_close_or_a_cancel_before_make_ends_the_work_at_once(stage, how, kind):
    watching = ended_at(stage, how)
    flow = watching.flow
    kept = list(flow.record.kept)
    for _ in range(2):
        step = flow.step()
        assert (step.kind, step.alert) == (kind, False)
    assert flow.record.kept == kept
    assert flow.visits()[-1][0] is stage
    later = flow.now + flow.limits.of(stage) * 10
    assert flow.orchestrator.past_limit(flow.work, later) is None
