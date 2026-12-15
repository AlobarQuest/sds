"""Rule 4, the conveyor's part: work that stands nowhere can only go to Intake, and work whose
record holds no first entry from one of Intake's two doors goes no further."""

import pytest

from sds.intake.stage import IntakeStage
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import StageLine
from sds.orchestrator.stages import Stage


def test_rule_4_the_first_move_is_to_intake(flow):
    flow.step()
    assert flow.visits() == [(Stage.INTAKE, 1)]


def test_rule_4_work_whose_record_holds_no_door_never_leaves_intake(flow):
    flow.stages[Stage.INTAKE] = IntakeStage()
    flow.step()

    for _ in range(3):
        with pytest.raises(StageRaisedError):
            flow.step()

    assert flow.visits() == [(Stage.INTAKE, 1)]
    assert flow.of(StageLine) == []
