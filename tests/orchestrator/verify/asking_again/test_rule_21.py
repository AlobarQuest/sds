"""Rule 21 for Verify's tries: a step run again before a try's reply gives the same call, and work
whose tries are used, or whose try waits for its reply, stays at Verify, where its time limit
raises it."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.verify.stage import FILES_READ
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ, given


def test_rule_21_the_same_given_gives_the_same_next_try(asking):
    asking.read = COULDNT_READ
    flow = asking.to_the_check()
    stage = flow.stages[Stage.VERIFY]
    first, again = stage.run(given(flow)), stage.run(given(flow))
    assert first == again
    assert first.call is not None
    assert first.call.name == try_name(FILES_READ, 2)


def test_rule_21_work_past_its_last_try_is_raised_past_its_limit(asking):
    flow = asking.flow
    asking.read = COULDNT_READ
    asking.to_the_check()
    asking.through_the_tries()
    asking.raised()
    past = flow.orchestrator.past_limit(flow.work, flow.now + flow.limits.of(Stage.VERIFY) * 2)
    assert past is not None
    assert past.stage is Stage.VERIFY


def test_rule_21_work_whose_try_has_no_reply_is_raised_past_its_limit(asking):
    flow = asking.flow
    asking.read_by_try = {1: COULDNT_READ, 2: None}
    asking.to_the_check()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    limit = flow.limits.of(Stage.VERIFY)
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit) is None
    past = flow.orchestrator.past_limit(flow.work, flow.now + limit + timedelta(seconds=1))
    assert past is not None
    assert past.stage is Stage.VERIFY
