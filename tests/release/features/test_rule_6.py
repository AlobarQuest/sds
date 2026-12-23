"""Rule 6: a member whose Deploy is off still gets Release's done line, which says the change is on
the default branch and that nothing was deployed, and why."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.release.stage import PUT
from tests.release.after_the_merge.deploys.conftest import Deploying
from tests.release.conftest import COMMIT
from tests.release.features.conftest import DEPLOY, turned_off


def test_rule_6_with_deploy_off_release_merges_and_its_line_says_nothing_was_deployed():
    deploying = turned_off(Deploying(), DEPLOY)
    flow = deploying.steps_to(PUT)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    [line] = deploying.release_lines()
    assert (line.outcome, line.line) == (
        Outcome.DONE,
        f"the candidate's commit {COMMIT} is on the default branch, and SDS deployed nothing, "
        "since Deploy is off for the member",
    )
    assert deploying.names() == [PUT]
    assert deploying.landlord.placed == deploying.app.placed == []
