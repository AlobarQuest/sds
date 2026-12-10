"""Rule 27 after the merge: Release's done line names the exact candidate Verify checked, its
commit from this round's `Made`, never the later commit a reply of already there names."""

from sds.orchestrator.entries import Made, Outcome, StageLine
from sds.orchestrator.stages import Stage
from tests.release.after_the_merge.conftest import AfterTheMerge
from tests.release.conftest import ANSWERS, TIP


def test_rule_27_the_done_line_names_the_commit_verify_checked():
    releasing = AfterTheMerge()
    releasing.answer = ANSWERS["already there"]
    flow = releasing.to_the_reply()
    flow.step()
    [made] = flow.of(Made)
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE]
    assert line.outcome is Outcome.DONE
    assert made.candidate.commit is not None
    assert made.candidate.commit in line.line
    assert TIP not in line.line
