"""Rule 21, for a moved default branch: Release run again on the same record gives back the same
failed line, and the steps after the line is written move the work to Make and run Make, adding
no second Release line and asking nothing again. The flow's Make is scripted; Make's rebuild isn't
joined (D-99)."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.release.stage import ReleaseStage
from tests.release.conftest import ANSWERS

REFUSED = ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]


def test_rule_21_the_same_given_gives_the_same_failed_line(releasing):
    releasing.answer = REFUSED
    releasing.to_the_reply()
    given = releasing.given()
    assert ReleaseStage().run(given) == ReleaseStage().run(given)


def test_rule_21_a_retry_after_the_line_adds_no_second_line(releasing):
    releasing.answer = REFUSED
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.MOVED
    assert flow.step().kind is StepKind.RAN
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    lines = [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]
    assert [line.round for line in lines] == [1]
    assert flow.of(Stuck) == []
    assert len(flow.module.placed) == 1
