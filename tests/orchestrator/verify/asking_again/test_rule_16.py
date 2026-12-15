"""Rule 16 for Verify's tries: a read a person did by hand, standing in for the GitHub module, is
never asked again, whatever it says. SDS doesn't take their word for it."""

from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.verify import touched_files
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ


def test_rule_16_a_persons_couldnt_check_is_never_asked_again(asking):
    flow = asking.flow
    del flow.modules[MODULE]
    flow.person.script = lambda placed: Reply(by=flow.client, data=COULDNT_READ)
    asking.to_verify()
    for _ in range(4):
        flow.step()
    assert touched_files.CHECK in str(asking.raised())
    assert len(asking.files_calls()) == 1


def test_rule_16_a_persons_later_try_ends_the_tries(asking):
    flow = asking.flow
    asking.read = COULDNT_READ
    asking.to_the_check()
    del flow.modules[MODULE]
    flow.person.script = lambda placed: Reply(by=flow.client, data=COULDNT_READ)
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert touched_files.CHECK in str(asking.raised())
    assert len(asking.files_calls()) == 2
