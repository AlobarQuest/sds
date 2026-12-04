"""Rule 16 at Verify: a files read a person did by hand, standing in for the GitHub module, is
couldn't check. SDS doesn't take their word for it, whatever it says."""

from sds.modules.github.files_changed_call import MODULE, asked
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Outcome
from sds.verify import touched_files
from tests.orchestrator.verify.conftest import APPROVED_FILE, files_answer


def test_rule_16_a_persons_files_read_is_couldnt_check(verifying):
    flow = verifying.flow
    del flow.modules[MODULE]
    flow.person.script = lambda placed: Reply(
        by=flow.client, data=files_answer([APPROVED_FILE], *asked(placed.call.ask))
    )
    verifying.to_verify()
    flow.step()
    [called] = verifying.files_calls()
    assert called.stands_in_for == MODULE
    flow.step()
    [replied] = verifying.replies()
    assert replied.stood_in_for == MODULE
    assert touched_files.CHECK in str(verifying.raised())
    assert verifying.verify_lines() == []
    assert flow.module.placed == []


def test_rule_16_the_modules_own_files_read_is_read(verifying):
    verifying.to_the_check()
    [replied] = verifying.replies()
    assert replied.stood_in_for is None
    assert verifying.outcome() is Outcome.DONE
