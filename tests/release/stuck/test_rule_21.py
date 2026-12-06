"""Rule 21, for work Release gives out as stuck: a step run again gives an equal step and adds
nothing, and the write isn't asked again."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Stuck
from tests.release.conftest import ANSWERS


def test_rule_21_a_second_step_is_equal_and_adds_nothing(releasing):
    releasing.answer = ANSWERS[f"refused: {Why.GITHUB.name}"]
    flow = releasing.to_the_reply()
    first = flow.step()
    kept = list(flow.record.kept)
    second = flow.step()
    assert first == second
    assert first.kind is StepKind.STUCK
    assert flow.record.kept == kept
    assert len(flow.of(Stuck)) == 1
    assert len(flow.module.placed) == 1
