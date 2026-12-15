"""Rule 21 at Verify: a read the module couldn't check in each of its tries leaves the work at
Verify with no line, where its time limit raises it. Running the stage again reads the same last
try's reply, and raises again, with no further call."""

from datetime import timedelta

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.verify.dependency_move import COMMIT_HOLDS_NEW
from tests.orchestrator.verify.conftest import BASE, COMMIT

COULDNT_READ = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="made up"))


def test_rule_21_a_kept_couldnt_check_reply_raises_each_time_after_its_last_try(verifying):
    verifying.read = COULDNT_READ
    verifying.to_the_check()
    verifying.through_the_tries()
    first = verifying.raised()
    second = verifying.raised()
    assert str(first) == str(second)
    assert len(verifying.files_calls()) == TRIES
    assert len(verifying.flow.module.placed) == TRIES + 1
    assert verifying.verify_lines() == []


def test_rule_21_work_held_at_verify_by_couldnt_check_is_raised_past_its_limit(verifying):
    flow = verifying.flow
    verifying.read = COULDNT_READ
    verifying.to_the_check()
    verifying.through_the_tries()
    verifying.raised()
    limit = flow.limits.of(Stage.VERIFY)
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit) is None
    past = flow.orchestrator.past_limit(flow.work, flow.now + limit + timedelta(seconds=1))
    assert past is not None
    assert past.stage is Stage.VERIFY


def test_rule_21_a_kept_couldnt_check_locked_read_raises_each_time_after_its_last_try(updating):
    updating.at_commit = Read.COULDNT_CHECK
    updating.to_the_checks()
    updating.through_the_tries()
    first = updating.raised()
    second = updating.raised()
    assert str(first) == str(second)
    assert COMMIT_HOLDS_NEW in str(first)
    assert len(updating.locked_calls()) == TRIES
    assert len(updating.flow.module.placed) == 1 + TRIES + 1
    assert updating.verify_lines() == []


def test_rule_21_work_a_base_that_moved_ended_is_finished_and_not_waiting(updating):
    """D-124: the ended work isn't left waiting, so no limit raises it, and a step again adds
    nothing."""
    flow = updating.flow
    updating.at_base = "1.2.4"
    updating.to_the_checks()
    flow.run()
    kept = list(flow.record.kept)
    assert flow.step().kind is StepKind.FINISHED
    assert flow.record.kept == kept
    assert flow.orchestrator.past_limit(flow.work, flow.start + timedelta(hours=100)) is None
