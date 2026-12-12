"""Rule 35 for the sets: under the Warden's stop, no set is asked, and nothing is added."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stop import Switch
from sds.release.deploy import HEAD
from tests.release.after_the_merge.sets.conftest import Setting


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_the_work_before_any_set(switch):
    setting = Setting()
    flow = setting.steps_to(HEAD)
    assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)
    flow.stop.script = lambda stage: switch
    for _ in range(3):
        assert flow.step().kind is StepKind.HELD
    assert flow.record.kept == kept
    assert setting.sets_placed() == []
