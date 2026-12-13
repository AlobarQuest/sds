"""Rule 25, at Make: the work also names the launch this round's start gave, read from the work's
own start reply at Make in that round, by the module itself, strictly against the start's own kept
ask (rule 30), so Make's remove may say it deletes that launch. Nothing else names a launch: not
another stage, another round, another work, a reply that can't be read, a start that gave no
launch, or a person's reply."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    LAUNCH,
    MEMBER,
    START_ANSWERS,
    START_CALL,
    WORK,
    AtMake,
    start_reply,
)

WARDEN = Actor(ActorKind.WARDEN, "the Warden")


def at_the_start(data=None, **changes):
    at = AtMake().to_the_start()
    return at.started(START_CALL, start_reply() if data is None else data, **changes)


def test_rule_25_at_make_the_work_names_the_launch_this_rounds_start_gave():
    assert at_the_start().given().named() == {MEMBER, LAUNCH}


def test_rule_25_before_the_starts_reply_no_launch_is_named():
    assert AtMake().to_the_start().given().named() == {MEMBER}


@pytest.mark.parametrize(
    "changed",
    [
        {"stage": Stage.VERIFY},
        {"stage": Stage.WATCH_AND_REPORT},
        {"round": 2},
        {"work": "work-2"},
    ],
)
def test_rule_25_no_launch_is_named_at_another_stage_round_or_work(changed):
    given = at_the_start().given()
    assert LAUNCH not in replace(given, **changed).named()


def test_rule_25_a_start_made_for_another_work_names_no_launch():
    entries = tuple(
        replace(entry, work="work-2") if entry.stage is Stage.MAKE else entry
        for entry in at_the_start().entries()
    )
    assert LAUNCH not in Given(WORK, Stage.MAKE, 1, entries).named()


@pytest.mark.parametrize(
    "data",
    [
        "not JSON",
        "{}",
        start_reply(number=2),
        start_reply(START_ANSWERS["ended"]),
        start_reply(START_ANSWERS["refused"]),
        start_reply(START_ANSWERS["couldn't check"]),
    ],
)
def test_rule_25_a_start_reply_that_cant_be_read_or_gave_no_launch_names_nothing(data):
    assert at_the_start(data).given().named() == {MEMBER}


def test_rule_25_a_persons_reply_to_the_start_names_no_launch():
    at = at_the_start(by=WARDEN, stood_in_for="secret-store")
    assert at.given().named() == {MEMBER}


def test_rule_25_a_reply_to_a_call_that_isnt_a_start_names_no_launch():
    at = AtMake().to_the_start().reply(START_CALL, start_reply())
    assert at.given().named() == {MEMBER}
