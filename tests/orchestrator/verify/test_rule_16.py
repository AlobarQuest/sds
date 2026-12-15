"""Rule 16 at Verify: a files read or a locked version read a person did by hand, standing in for
the GitHub module, is couldn't check. SDS doesn't take their word for it, whatever it says."""

from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.verify import touched_files
from sds.verify.dependency_move import BASE_HOLDS_OLD, COMMIT_HOLDS_NEW, LOCKED_VERSIONS
from tests.orchestrator.verify.conftest import APPROVED_FILE, files_answer, locked_answer


def test_rule_16_a_persons_files_read_is_couldnt_check(verifying):
    flow = verifying.flow
    del flow.modules[MODULE]
    flow.person.script = lambda placed: Reply(by=flow.client, data=files_answer([APPROVED_FILE]))
    verifying.to_verify()
    flow.step()
    [called] = verifying.files_calls()
    assert called.stands_in_for == MODULE
    flow.step()
    [replied] = verifying.replies()
    assert replied.stood_in_for == MODULE
    flow.step()
    flow.step()
    assert touched_files.CHECK in str(verifying.raised())
    assert verifying.verify_lines() == []
    assert flow.module.placed == []


def test_rule_16_the_modules_own_files_read_is_read(verifying):
    verifying.to_the_check()
    assert [replied.stood_in_for for replied in verifying.replies()] == [None, None]
    assert verifying.outcome() is Outcome.DONE


def test_rule_16_a_persons_locked_version_read_is_couldnt_check(updating):
    flow = updating.flow
    updating.to_verify()
    flow.step()
    flow.step()
    del flow.modules[MODULE]
    flow.person.script = lambda placed: Reply(by=flow.client, data=locked_answer())
    flow.step()
    [called] = updating.locked_calls()
    assert called.stands_in_for == MODULE
    flow.step()
    replied = updating.replies()[-1]
    assert (replied.name, replied.stood_in_for) == (LOCKED_VERSIONS, MODULE)
    flow.step()
    flow.step()
    raised = str(updating.raised())
    assert BASE_HOLDS_OLD in raised
    assert COMMIT_HOLDS_NEW in raised
    assert touched_files.CHECK not in raised
    assert updating.verify_lines() == []


def test_rule_16_the_modules_own_locked_version_read_is_read(updating):
    updating.to_the_checks()
    assert [replied.stood_in_for for replied in updating.replies()] == [None, None, None]
    assert updating.outcome() is Outcome.DONE
