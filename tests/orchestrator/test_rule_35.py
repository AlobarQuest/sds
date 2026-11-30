"""Rule 35, the conveyor's part: the Warden's stop is asked before every move and every call."""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch

CALLS = {
    "person": PersonCall(name="a", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT),
    "model": ModelCall(name="a", ask="?"),
    "module": ModuleCall(name="a", ask="?", module="module-1"),
}


def raises(stage):
    raise OSError("the switch can't be reached")


ANSWERS = {
    "stopped": lambda stage: Switch.STOPPED,
    "can't be read": lambda stage: Switch.UNREADABLE,
    "no answer": lambda stage: None,
    "true": lambda stage: True,
    "false": lambda stage: False,
    "a word": lambda stage: "clear",
    "an error": raises,
}


@pytest.mark.parametrize("answer", ANSWERS)
def test_rule_35_nothing_enters_unless_the_stop_is_clear(flow, answer):
    flow.stop.script = ANSWERS[answer]
    assert flow.run().kind is StepKind.HELD
    assert flow.record.kept == []


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("stage", Stage)
def test_rule_35_no_stage_runs_unless_the_stop_is_clear(flow, stage, answer):
    flow.run_to(stage)
    before = list(flow.record.kept)
    flow.stop.script = ANSWERS[answer]
    assert flow.run().kind is StepKind.HELD
    assert flow.stages[stage].given == []
    assert flow.record.kept == before


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("stage", list(Stage)[:-1])
def test_rule_35_no_work_moves_unless_the_stop_is_clear(flow, stage, answer):
    flow.run_to(stage)
    flow.step()
    flow.accept()
    flow.stop.script = ANSWERS[answer]
    assert flow.run().kind is StepKind.HELD
    assert flow.visits()[-1][0] is stage


@pytest.mark.parametrize("answer", ANSWERS)
@pytest.mark.parametrize("station", CALLS)
def test_rule_35_no_station_is_called_unless_the_stop_is_clear(flow, station, answer):
    flow.stages[Stage.MAKE].calls_then_done(CALLS[station])
    flow.run_to(Stage.MAKE)
    flow.step()
    flow.stop.script = ANSWERS[answer]
    assert flow.run().kind is StepKind.HELD
    assert getattr(flow, station).placed == []


def test_rule_35_the_stop_is_asked_before_each_act_and_not_once(flow):
    """Pull the stop during each act in turn: nothing after that act happens."""
    flow.stages[Stage.MAKE].calls_then_done(CALLS["module"])
    flow.run_accepted()
    acts = len(flow.stop.asked)
    for clear in range(acts):
        flow.record.kept = []
        flow.stop.asked = []
        flow.stop.script = lambda stage, clear=clear: (
            Switch.CLEAR if len(flow.stop.asked) <= clear else Switch.STOPPED
        )
        step = flow.run()
        if step.kind is StepKind.WAITING:
            flow.accept()
            step = flow.run()
        assert step.kind is StepKind.HELD
        assert len(flow.stop.asked) == clear + 1


def test_rule_35_the_stop_is_asked_about_the_stage_that_would_act(flow):
    flow.run_to(Stage.MAKE)
    flow.stop.asked = []
    flow.step()
    assert flow.stop.asked == [Stage.MAKE]


def test_rule_35_a_stage_that_is_stopped_does_not_stop_the_others(flow):
    flow.stop.script = lambda stage: Switch.STOPPED if stage is Stage.VERIFY else Switch.CLEAR
    assert flow.run().kind is StepKind.HELD
    assert flow.visits()[-1][0] is Stage.VERIFY
    assert flow.stages[Stage.MAKE].given != []
    assert flow.stages[Stage.VERIFY].given == []


def test_rule_35_work_goes_on_from_where_it_was_when_the_stop_is_lifted(flow):
    flow.run_to(Stage.MAKE)
    flow.stop.script = lambda stage: Switch.STOPPED
    flow.run()
    flow.stop.script = lambda stage: Switch.CLEAR
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_rule_35_a_held_step_says_why_and_not_what_the_error_said(flow):
    flow.stop.script = raises
    step = flow.run()
    assert "OSError" in step.reason
    assert "reached" not in step.reason


def test_rule_35_the_conveyor_refuses_to_start_without_the_stop(flow):
    flow.stop = None
    with pytest.raises(ValueError, match="stop"):
        flow.orchestrator
