"""Rule 21 at Make: a step run again does no harm, and work never waits silently. The same given
gives the same call; a last try's couldn't check raises each time with no call; and a run still
running, asked again on later steps, leaves the work at Make, where its time limit raises it."""

from dataclasses import replace
from datetime import timedelta

from sds.make.errors import CouldntCheckError
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    HEAD_COULDNT,
    HEAD_READ,
    INSTALL,
    RUN_ANSWERS,
    STAGE,
    WRITE,
    WRITE_ANSWERS,
    AtMake,
    asked_again,
    run_reply,
    try_of,
    write_reply,
)


def test_rule_21_the_same_given_gives_the_same_ask_again_of_a_running_run():
    at = AtMake().to_the_install().reply(INSTALL, run_reply(RUN_ANSWERS["running"]))
    given = at.given()
    first, again = replace(STAGE).run(given), replace(STAGE).run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == asked_again(INSTALL, 2)


def test_rule_21_a_last_tries_couldnt_check_raises_each_time_with_no_call():
    at = AtMake()
    for number in (1, 2, 3):
        at.reply(try_of(HEAD_READ, number), HEAD_COULDNT)
    assert str(at.raised(CouldntCheckError)) == str(at.raised(CouldntCheckError))


def test_rule_21_a_run_still_running_is_raised_past_makes_limit(making):
    flow = making.to_make()
    arrived = flow.now
    making.runs = {
        INSTALL: RUN_ANSWERS["running"],
        asked_again(INSTALL, 2): RUN_ANSWERS["running"],
    }
    making.asked_and_replied(5)
    assert [call.name for call in making.calls()][-2:] == [INSTALL, asked_again(INSTALL, 2)]
    assert flow.step().kind is StepKind.RAN
    assert making.calls()[-1].name == asked_again(INSTALL, 3)
    limit = flow.limits.of(Stage.MAKE)
    assert flow.orchestrator.past_limit(flow.work, arrived + limit) is None
    past = flow.orchestrator.past_limit(flow.work, arrived + limit + timedelta(seconds=1))
    assert past is not None
    assert past.stage is Stage.MAKE


def test_rule_21_the_same_given_gives_the_same_ask_again_of_a_running_write():
    at = AtMake().to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS["running"]))
    given = at.given()
    first, again = replace(STAGE).run(given), replace(STAGE).run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == asked_again(WRITE, 2)
