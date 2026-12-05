"""Rule 25 for Verify's tries: each try asks what the first asked, of the same module, and acts on
nothing, and the contract accepts each try's call."""

from sds.modules.github.answers import Read
from sds.orchestrator.stage_contract import contract_problems
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ, given
from tests.orchestrator.verify.conftest import locked_answer


def same_but_the_name(calls):
    return {
        (each.call.ask, each.call.module, each.call.may_act_on, each.call.may_delete)
        for each in calls
    }


def test_rule_25_each_files_try_asks_the_same_and_acts_on_nothing(asking):
    asking.read = COULDNT_READ
    asking.to_the_check()
    asking.through_the_tries()
    [(ask, module, may_act_on, may_delete)] = same_but_the_name(asking.files_calls())
    assert (module, may_act_on, may_delete) == ("github", (), ())
    assert len(asking.files_calls()) == TRIES


def test_rule_25_each_locked_try_asks_the_same_and_acts_on_nothing(asking_locked):
    asking_locked.locked = locked_answer(at_commit=Read.COULDNT_CHECK)
    asking_locked.to_the_checks()
    asking_locked.through_the_tries()
    [(ask, module, may_act_on, may_delete)] = same_but_the_name(asking_locked.locked_calls())
    assert (module, may_act_on, may_delete) == ("github", (), ())
    assert len(asking_locked.locked_calls()) == TRIES


def test_rule_25_the_contract_accepts_each_try(asking):
    flow = asking.flow
    asking.read = COULDNT_READ
    asking.to_the_check()
    stage = flow.stages[Stage.VERIFY]
    for _ in range(TRIES - 1):
        given_now = given(flow)
        returned = stage.run(given_now)
        assert contract_problems(given_now, returned) == ()
        flow.step()
        flow.step()
