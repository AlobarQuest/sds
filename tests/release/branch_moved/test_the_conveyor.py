"""On the conveyor, GitHub's refusal because the default branch moved writes one failed Release
line in round 1, saying so, and the work moves to Make in round 2. Make's rebuild isn't joined
(D-99): the flow's Make is scripted, so these tests stop at the move."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Outcome, StageLine, Stuck
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.release.stage import MOVED_LINE
from tests.release.conftest import ANSWERS, MARKER

MOVED = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)


def releases_lines(flow):
    return [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]


def test_the_refusal_writes_one_failed_line_with_the_fact(releasing):
    releasing.answer = ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]
    flow = releasing.to_the_reply()
    step = flow.step()
    [line] = releases_lines(flow)
    assert (line.round, line.outcome, line.line, line.facts) == (
        1,
        Outcome.FAILED,
        MOVED_LINE,
        (MOVED,),
    )
    # Where the work goes next is the orchestrator's decision, so Release's line doesn't say it.
    assert "Make" not in line.line and "round" not in line.line
    assert line.by == flow.instance
    assert step.kind is StepKind.RAN
    assert not step.alert
    assert flow.of(Stuck) == []


def test_the_next_step_moves_the_work_to_make_in_a_rebuilt_round(releasing):
    releasing.answer = ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]
    flow = releasing.to_the_reply()
    flow.step()
    step = flow.step()
    assert step.kind is StepKind.MOVED
    assert not step.alert
    assert flow.visits()[-1] == (Stage.MAKE, 2)
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert (place.stage, place.round, place.rebuilt_rounds) == (Stage.MAKE, 2, (2,))
    assert flow.of(Stuck) == []
    assert len(flow.module.placed) == 1


def test_a_refusal_on_a_later_try_fails_with_no_further_try(releasing):
    releasing.answer_by_try = {
        1: ANSWERS["couldn't check"],
        2: ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"],
    }
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    [line] = releases_lines(flow)
    assert (line.outcome, line.line, line.facts) == (Outcome.FAILED, MOVED_LINE, (MOVED,))
    assert flow.step().kind is StepKind.MOVED
    assert len(flow.module.placed) == 2
    assert [entry for entry in flow.of(Moved) if entry.stage is Stage.MAKE][-1].round == 2


def test_rule_23_no_entry_release_adds_holds_the_writes_reason(releasing):
    """The module's reply never holds the writer's reason, so this guards the stage's own line."""
    releasing.answer = ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]
    flow = releasing.to_the_reply()
    flow.step()
    flow.step()
    assert all(MARKER not in repr(entry) for entry in flow.record.kept)
