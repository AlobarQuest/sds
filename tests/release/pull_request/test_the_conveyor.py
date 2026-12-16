"""On the conveyor, a default branch that requires a pull request: merged with the candidate's
files, Release's done line names the merge commit; merged with other files, or refused because the
branch doesn't refuse a pull request that's behind it, the work is stuck at Release, by one stuck
entry naming the write's reply, and the step is an alert. Neither gives Release a line."""

import pytest

from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.release.merged import merge_commit
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS, COMMIT

MERGE = "6" * 40
TREE = "7" * 40


def merged(tree=TREE):
    return PutAnswer("made-up", Put.MERGED, MERGE, tree=tree, candidate_tree=TREE)


def releases_lines(flow):
    return [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]


def test_a_merge_with_the_candidates_files_gives_a_done_line_naming_the_merge_commit(releasing):
    releasing.answer = merged()
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    [line] = releases_lines(flow)
    assert line.outcome is Outcome.DONE
    assert MERGE in line.line and COMMIT not in line.line
    assert flow.of(Stuck) == []
    assert merge_commit(flow.record.entries(flow.work), flow.work, 1) == MERGE


@pytest.mark.parametrize(
    "answer",
    [merged(tree="8" * 40), ANSWERS[f"refused: {Why.NO_BEHIND_RULE.name}"]],
    ids=["other files", "no rule against a pull request behind"],
)
def test_the_work_is_stuck_on_the_writes_reply_and_nothing_is_live(releasing, answer):
    releasing.answer = answer
    flow = releasing.to_the_reply()
    step = flow.step()
    [stuck] = flow.of(Stuck)
    assert (stuck.stage, stuck.round, stuck.call_name) == (Stage.RELEASE, 1, PUT)
    assert stuck.by == flow.instance
    assert (step.kind, step.alert) == (StepKind.STUCK, True)
    assert releases_lines(flow) == []
    assert len(flow.module.placed) == 1
