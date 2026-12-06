"""Rule 35, for work Release would give out as stuck: the Warden's stop comes first, and nothing is
added."""

import pytest

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Stuck
from sds.orchestrator.stop import Switch
from tests.release.conftest import ANSWERS


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_the_work_before_it_is_stuck(releasing, switch):
    releasing.answer = ANSWERS[f"refused: {Why.GITHUB.name}"]
    flow = releasing.to_the_reply()
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: switch
    assert flow.step().kind is StepKind.HELD
    assert flow.of(Stuck) == []
    assert flow.record.kept == kept
