"""Rule 21 for the sets: a set the module itself couldn't check is asked again with the same ask, up
to `TRIES` tries, then raises by name, and the work waits at Release, an alert past its limit.
Running a step again asks nothing twice."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.this_round import TRIES
from sds.orchestrator.waiting import is_waiting, past_its_limit
from sds.release.calls import CouldntCheckError
from sds.release.sets import SET_TRIES_USED
from tests.orchestrator.waiting.conftest import past_the_limit
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import THE_PART, tried
from tests.release.after_the_merge.sets.conftest import (
    COULDNT_SET,
    FIRST,
    SET_FIRST,
    Setting,
    headed,
    set_reply,
)
from tests.release.conftest import WORK


def test_rule_21_a_set_that_couldnt_check_is_asked_again_with_the_same_ask_then_raises():
    at = headed()
    first = run_with(at, THE_PART).call
    assert first is not None
    asks = [first.ask]
    for number in range(1, TRIES):
        at.reply(set_reply(FIRST, COULDNT_SET), name=tried(SET_FIRST, number))
        again = run_with(at, THE_PART).call
        assert again is not None
        assert again.name == tried(SET_FIRST, number + 1)
        asks.append(again.ask)
    assert len(set(asks)) == 1
    at.reply(set_reply(FIRST, COULDNT_SET), name=tried(SET_FIRST, TRIES))
    with pytest.raises(CouldntCheckError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value) == (
        f"{WORK}: Release couldn't check the set's reply, because {SET_TRIES_USED}"
    )


def test_rule_21_running_a_step_again_while_a_set_is_out_adds_no_second_call():
    setting = Setting()
    setting.answers = {SET_FIRST: None}
    flow = setting.steps_to(SET_FIRST)
    for _ in range(2):
        assert flow.step().kind is StepKind.WAITING
    assert setting.names().count(SET_FIRST) == 1
    assert len(set(setting.sets_placed())) == 1


def test_rule_21_running_the_stage_twice_on_one_record_gives_the_same_call():
    at = headed()
    assert run_with(at, THE_PART) == run_with(at, THE_PART)


def test_rule_21_after_the_sets_tries_the_work_waits_at_release_and_is_an_alert_past_its_limit():
    setting = Setting()
    setting.answers = {tried(SET_FIRST, number): COULDNT_SET for number in range(1, TRIES + 1)}
    flow = setting.steps_to(tried(SET_FIRST, TRIES))
    assert flow.step().kind is StepKind.REPLIED
    setting.raised(CouldntCheckError)
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.stuck is None
    assert not is_waiting(place, past_its_limit(flow.limits, place, flow.now))
    flow.now = past_the_limit(flow)
    assert is_waiting(place, past_its_limit(flow.limits, place, flow.now))
