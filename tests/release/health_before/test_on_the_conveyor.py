"""The health read before the merge on the conveyor: the step reads the member's footprint Release
part before the merge, and for an app that deploys places the health call first. A failed read
goes on to the write and the done line, and the record keeps only its call and reply, which
`failing_before_the_merge` reads. An app that doesn't deploy places the write first."""

from sds.checks.result import Answer
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.record.member_entries import MemberName
from sds.release.deploy import RUNNING
from sds.release.failing_before import failing_before_the_merge
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.after_the_merge.conftest import THE_MEMBER, AfterTheMerge
from tests.release.after_the_merge.deploys.conftest import Deploying
from tests.release.conftest import COMMIT, MODULE_ACTOR


def failing(placed):
    host, path = health.asked(placed.call.ask)
    answer = HealthAnswer(Answer.FAILED, reason=health.FAILED_READ)
    return Reply(by=MODULE_ACTOR, data=health.reply(host, path, answer))


def test_the_part_is_given_before_the_merge_and_the_health_call_is_placed_first():
    deploying = Deploying()
    flow = deploying.to_release()
    assert deploying.reader.asked == []
    assert flow.step().kind is StepKind.RAN
    assert deploying.reader.asked == [MemberName.of(THE_MEMBER)]
    assert deploying.names() == [HEALTH]
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    assert deploying.names() == [HEALTH, PUT]


def test_a_failed_read_goes_on_to_the_write_and_the_done_line():
    deploying = Deploying()
    deploying.health.script = failing
    flow = deploying.steps_to(PUT)
    assert deploying.release_lines() == []
    while not deploying.release_lines():
        assert flow.step().kind in (StepKind.RAN, StepKind.REPLIED)
    [line] = deploying.release_lines()
    assert (line.outcome, line.line) == (Outcome.DONE, f"the candidate's commit {COMMIT} {RUNNING}")
    assert (line.names, line.facts) == ((), ())
    entries = flow.record.entries(flow.work)
    assert failing_before_the_merge(entries, flow.work, 1) is True


def test_an_app_that_doesnt_deploy_places_the_write_first():
    releasing = AfterTheMerge()
    flow = releasing.to_release()
    assert flow.step().kind is StepKind.RAN
    assert [called.call.name for called in releasing.calls()] == [PUT]
    assert releasing.health.placed == []
