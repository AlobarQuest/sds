"""On the conveyor, the landlord's refusal of a set adds one stuck entry, by the instance, naming
the set whose reply holds the refusal; the step says the work is stuck, and Release writes no line
for its round (D-160, as D-143)."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Stuck
from sds.orchestrator.stages import Stage
from tests.release.after_the_merge.sets.conftest import REFUSED_SET, SET_SECOND, Setting


def test_a_refused_set_adds_one_stuck_entry_naming_its_reply():
    setting = Setting()
    setting.answers = {SET_SECOND: REFUSED_SET}
    flow = setting.steps_to(SET_SECOND)
    assert flow.step().kind is StepKind.REPLIED
    step = flow.step()
    [stuck] = flow.of(Stuck)
    assert (stuck.stage, stuck.round, stuck.call_name) == (Stage.RELEASE, 1, SET_SECOND)
    assert stuck.by == flow.instance
    assert (step.kind, step.reason) == (StepKind.STUCK, stuck.said)
    assert step.alert
    assert setting.release_lines() == []
