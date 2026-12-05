"""Rule 21 at Verify: a read that couldn't check leaves the work at Verify with no line, where its
time limit raises it. Running the stage again reads the same kept reply, and raises again, with no
second call."""

from datetime import timedelta

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, reply
from sds.orchestrator.stages import Stage
from sds.verify.dependency_move import COMMIT_HOLDS_NEW
from tests.orchestrator.verify.conftest import BASE, COMMIT

COULDNT_READ = reply(BASE, COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="made up"))


def test_rule_21_a_kept_couldnt_check_reply_raises_each_time_with_no_second_call(verifying):
    verifying.read = COULDNT_READ
    verifying.to_the_check()
    first = verifying.raised()
    second = verifying.raised()
    assert str(first) == str(second)
    assert len(verifying.files_calls()) == 1
    assert len(verifying.flow.module.placed) == 1
    assert verifying.verify_lines() == []


def test_rule_21_work_held_at_verify_by_couldnt_check_is_raised_past_its_limit(verifying):
    flow = verifying.flow
    verifying.read = COULDNT_READ
    verifying.to_the_check()
    verifying.raised()
    limit = flow.limits.of(Stage.VERIFY)
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit) is None
    past = flow.orchestrator.past_limit(flow.work, flow.now + limit + timedelta(seconds=1))
    assert past is not None
    assert past.stage is Stage.VERIFY


def test_rule_21_a_kept_couldnt_check_locked_read_raises_each_time_with_no_second_call(updating):
    updating.at_commit = Read.COULDNT_CHECK
    updating.to_the_checks()
    first = updating.raised()
    second = updating.raised()
    assert str(first) == str(second)
    assert COMMIT_HOLDS_NEW in str(first)
    assert len(updating.locked_calls()) == 1
    assert len(updating.flow.module.placed) == 2
    assert updating.verify_lines() == []
