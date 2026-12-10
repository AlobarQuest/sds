"""Rule 21 for SDS's acceptance of the same change: a step run again after it kept the acceptance,
and before the move, adds only the move, never a second acceptance."""

from sds.modules.github.same_change import Compared
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedAsTheSameChange
from sds.orchestrator.stages import Stage
from tests.orchestrator.same_change.conftest import rebuilt_to_its_line


def test_rule_21_a_step_run_again_keeps_one_acceptance(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    flow.record.add(
        AcceptedAsTheSameChange(
            work=flow.work,
            stage=Stage.RELEASE,
            round=2,
            by=flow.instance,
            at=flow.now,
            matched_round=1,
        )
    )
    assert flow.step().kind is StepKind.MOVED
    assert len(flow.of(AcceptedAsTheSameChange)) == 1
    assert flow.visits()[-1] == (Stage.RELEASE, 2)
