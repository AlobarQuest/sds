"""Rule 21 for the pause between Make's asks of a step still running: the first ask never waits,
each later one waits the pause, so a step has a bounded number of asks, and a restart during a pause
only waits longer."""

from dataclasses import replace
from datetime import timedelta
from math import ceil

import pytest

from sds.make.step_ask_pause import is_a_later_ask_of_a_step
from sds.orchestrator.calls import Asked, ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    CLOSE,
    HEAD_READ,
    INSTALL,
    INSTALL_LIMIT,
    REMOVE,
    START_CALL,
    WRITE,
    after_retry,
    asked_again,
    try_of,
)
from tests.make.stage.step_ask_pause.conftest import PAUSE, STEPS

LATER = timedelta(seconds=PAUSE)
A_SECOND = timedelta(seconds=1)


@pytest.mark.parametrize("name", STEPS)
def test_rule_21_the_first_ask_doesnt_wait_and_each_later_one_waits_the_pause(paused, name):
    flow, steps, _ = paused(name, 2 * PAUSE)
    start = flow.now
    assert [flow.step().kind for _ in range(2)] == [StepKind.RAN, StepKind.REPLIED]
    assert steps.reached == [(name, start)]
    for number in (2, 3):
        assert flow.step().kind is StepKind.RAN
        assert flow.step().kind is StepKind.WAITING
        flow.now += LATER - A_SECOND
        assert flow.step().kind is StepKind.WAITING
        flow.now += A_SECOND
        assert flow.step().kind is StepKind.REPLIED
        assert steps.reached[-1] == (asked_again(name, number), start + (number - 1) * LATER)
    assert len(steps.reached) == 3


@pytest.mark.parametrize("name", STEPS)
@pytest.mark.parametrize("seconds", [240, INSTALL_LIMIT])
def test_rule_21_a_step_is_asked_at_most_once_a_pause_and_once_more(paused, making, name, seconds):
    flow, steps, _ = paused(name, seconds)
    most = 1 + ceil(seconds / PAUSE)
    end = flow.now + timedelta(seconds=seconds) + 2 * LATER
    while flow.visits()[-1][0] is Stage.MAKE:
        assert flow.now < end
        if flow.step().kind is StepKind.WAITING:
            flow.now += A_SECOND
        assert len(steps.reached) <= most
    assert len(steps.reached) > 1
    asks = [call.name for call in making.calls() if call.name.startswith(name)]
    assert asks == [asked for asked, _ in steps.reached]
    assert making.calls()[-1].name == REMOVE


@pytest.mark.parametrize("name", STEPS)
def test_rule_21_a_restart_during_a_pause_only_waits_longer(paused, name):
    flow, steps, restart = paused(name, 1)
    assert [flow.step().kind for _ in range(3)] == [StepKind.RAN, StepKind.REPLIED, StepKind.RAN]
    assert flow.step().kind is StepKind.WAITING
    flow.now += LATER - A_SECOND
    kept = list(flow.record.kept)
    restart()
    assert flow.step().kind is StepKind.WAITING
    flow.now += LATER - A_SECOND
    assert flow.step().kind is StepKind.WAITING
    assert flow.record.kept == kept
    assert len(steps.reached) == 1
    flow.now += A_SECOND
    assert flow.step().kind is StepKind.REPLIED
    assert [asked for asked, _ in steps.reached] == [name, asked_again(name, 2)]


LATER_WRITE = asked_again(WRITE, 2)


@pytest.mark.parametrize(
    ("name", "waits"),
    [
        (INSTALL, False),
        (WRITE, False),
        (try_of(INSTALL, 2), False),
        (after_retry(INSTALL, 2), False),
        (f"{WRITE}, attempt 2", False),
        (asked_again(INSTALL, 2), True),
        (asked_again(INSTALL, 25), True),
        (LATER_WRITE, True),
        (try_of(asked_again(INSTALL, 2), 3), True),
        (try_of(after_retry(asked_again(INSTALL, 10), 1), 2), True),
        (after_retry(f"{LATER_WRITE}, attempt 2", 1), True),
        (try_of(HEAD_READ, 2), False),
        (asked_again(START_CALL, 2), False),
        (asked_again(CLOSE, 2), False),
        (asked_again(REMOVE, 2), False),
    ],
)
def test_rule_21_only_a_later_ask_of_the_install_or_the_write_waits(name, waits):
    call = ModuleCall(name=name, ask="made-up", module="made-up")
    asked = Asked(work="work-1", stage=Stage.MAKE, round=1, call=call)
    assert is_a_later_ask_of_a_step(asked) is waits
    assert is_a_later_ask_of_a_step(replace(asked, stage=Stage.VERIFY)) is False
