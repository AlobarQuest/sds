"""Rule 21 for the write's tries: a step run again before a try's reply gives the same call, and
work whose try waits for its reply stays at Release, where its time limit raises it."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.release.stage import PUT, CouldntCheckError, ReleaseStage
from tests.release.conftest import ANSWERS


def test_rule_21_the_same_given_gives_the_same_next_try(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    releasing.to_the_reply()
    given = releasing.given()
    first, again = ReleaseStage().run(given), ReleaseStage().run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == try_name(PUT, 2)


def test_rule_21_a_last_tries_couldnt_check_raises_each_time_with_no_call(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    releasing.to_the_reply()
    releasing.through_the_tries()
    first = releasing.raised(CouldntCheckError)
    assert str(first) == str(releasing.raised(CouldntCheckError))


def test_rule_21_work_whose_try_has_no_reply_is_raised_past_its_limit(releasing):
    flow = releasing.flow
    releasing.answer_by_try = {1: ANSWERS["couldn't check"], 2: None}
    releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING
    limit = flow.limits.of(Stage.RELEASE)
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit) is None
    past = flow.orchestrator.past_limit(flow.work, flow.now + limit + timedelta(seconds=1))
    assert past is not None
    assert past.stage is Stage.RELEASE
