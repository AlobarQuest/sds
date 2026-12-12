"""Rule 35, the Warden's lift: the Warden's stop comes first. With it on, lifted work moves nowhere,
and once it's clear, the work goes round again at Make."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch
from tests.orchestrator.lift.conftest import made_round_two


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_with_the_wardens_stop_on_lifted_work_moves_nowhere(flow, lift, switch):
    lift()
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: switch
    assert [flow.step().kind for _ in range(2)] == [StepKind.HELD, StepKind.HELD]
    assert flow.record.kept == kept

    flow.stop.script = lambda stage: Switch.CLEAR
    assert flow.step().kind is StepKind.MOVED
    assert len(made_round_two(flow)) == 1
