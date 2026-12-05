"""Rule 25 for the write's tries: each try may act on the work's member alone and delete nothing,
as the first does, and the contract accepts each try's call."""

from sds.orchestrator.stage_contract import contract_problems
from sds.orchestrator.this_round import TRIES
from sds.release.stage import ReleaseStage
from tests.release.conftest import ANSWERS, MEMBER


def test_rule_25_each_try_may_act_on_the_member_alone(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    releasing.to_the_reply()
    releasing.through_the_tries()
    calls = releasing.calls()
    assert len(calls) == TRIES
    assert {(each.call.may_act_on, each.call.may_delete) for each in calls} == {((MEMBER,), ())}


def test_rule_25_the_contract_accepts_each_try(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    flow = releasing.to_the_reply()
    for _ in range(TRIES - 1):
        given = releasing.given()
        assert contract_problems(given, ReleaseStage().run(given)) == ()
        flow.step()
        flow.step()
