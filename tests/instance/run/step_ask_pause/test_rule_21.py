"""Rule 21 for the pause between Make's asks of an install still running, under the runner: a quick
install costs at most one pause and one pass, and another work moves on during the pause."""

from datetime import timedelta

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.entries import Moved, Replied, Requested
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import INSTALL, asked_again
from tests.make.stage.step_ask_pause.conftest import PAUSE

ANOTHER = "work-2"


@pytest.mark.parametrize("every", [7, 20, 30, 45])
def test_rule_21_a_quick_install_finishes_after_at_most_one_pause_and_one_pass(installing, every):
    flow, steps, runner = installing(2)
    start = flow.now
    runner.one_pass()
    while flow.visits()[-1][0] is Stage.MAKE:
        flow.now += timedelta(seconds=every)
        assert flow.now - start <= timedelta(seconds=PAUSE + every)
        runner.one_pass()
    assert [asked for asked, _ in steps.reached] == [INSTALL, asked_again(INSTALL, 2)]


def test_rule_21_another_work_moves_on_while_one_waits_its_pause(installing):
    flow, steps, runner = installing(600)
    runner.one_pass()
    flow.person.script = lambda placed: None
    asks = PersonCall(name="ask", ask="is it approved?", of=ActorKind.PERSON_AT_THE_CLIENT)
    flow.stages[Stage.DECIDE].calls_then_done(asks)
    flow.record.add(
        Requested(
            work=ANOTHER,
            stage=Stage.INTAKE,
            round=1,
            by=flow.client,
            at=flow.now,
            text="Another change.",
            client="client-a",
            member="member-a",
        )
    )
    flow.now += timedelta(seconds=1)
    runner.one_pass()
    moved = [entry.stage for entry in flow.of(Moved) if entry.work == ANOTHER]
    assert moved == [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE]
    assert len(steps.reached) == 1
    assert flow.of(Replied)[-1].call_name == INSTALL
