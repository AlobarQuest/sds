"""Rule 22, for work that came to the Warden: a model may only flag a case. Its entry decides
nothing: the work doesn't move, nothing is proposed, and no stage runs and no station is called."""

from dataclasses import fields

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, Entry, Proposed, StageLine
from sds.orchestrator.stages import Stage


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_rule_22_a_models_flag_moves_nothing_and_proposes_nothing(flow, came, case):
    came(case)
    kept = list(flow.record.kept)
    for _ in range(3):
        assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    assert flow.record.kept == kept
    assert flow.visits()[-1] == (Stage.PROPOSE, 1)
    assert flow.of(Proposed) == []
    assert [line for line in flow.of(StageLine) if line.stage is Stage.PROPOSE] == []


def test_rule_22_no_stage_runs_and_no_station_is_called(flow, came):
    came()
    flow.run()
    assert flow.stages[Stage.PROPOSE].given == []
    assert flow.stages[Stage.DECIDE].given == []
    assert (flow.person.placed, flow.model.placed, flow.module.placed) == ([], [], [])


def test_rule_22_the_entry_holds_the_case_and_nothing_a_model_wrote():
    own = {field.name for field in fields(CameToTheWarden)} - {f.name for f in fields(Entry)}
    assert own == {"case"}
