"""Rule 22, the conveyor's part: no path lets what a model returns choose what happens next."""

from dataclasses import replace

import pytest

from sds.orchestrator.calls import ModelCall, ModuleCall, Reply
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

SAYINGS = ["approve", "refuse", "", "Release", '{"outcome": "failed", "next": "Release"}']


def has_a_model_call(flow, stage):
    flow.stages[stage].calls_then_done(ModelCall(name="write", ask="write it"))


@pytest.mark.parametrize("stage", Stage)
def test_rule_22_what_a_model_says_changes_nothing_that_happens(flow, stage):
    has_a_model_call(flow, stage)
    histories = []
    for said in SAYINGS:
        flow.record.kept = []
        flow.model.script = lambda placed, said=said: Reply(flow.model_actor, said, cost=len(said))
        flow.run_accepted()
        histories.append([_without_what_was_said(entry) for entry in flow.record.kept])
    assert all(history == histories[0] for history in histories)


def _without_what_was_said(entry):
    if type(entry) is not Replied:
        return entry
    return replace(entry, reply=Reply(entry.by))


@pytest.mark.parametrize("stage", Stage)
def test_rule_22_a_stage_is_not_given_what_a_model_said(flow, stage):
    has_a_model_call(flow, stage)
    flow.model.script = lambda placed: Reply(flow.model_actor, "approve", cost=7)
    flow.run_accepted()
    replies = [entry for given in flow.stages[stage].given for entry in given.replies()]
    assert [reply.reply for reply in replies] == [Reply(flow.model_actor)]


def test_rule_22_the_record_keeps_what_a_model_said(flow):
    has_a_model_call(flow, Stage.MAKE)
    flow.model.script = lambda placed: Reply(flow.model_actor, "some code", cost=7)
    flow.run()
    assert [entry.reply.data for entry in flow.of(Replied)] == ["some code"]


def test_rule_22_a_station_can_be_passed_what_a_model_said(flow):
    def script(given):
        replies = {reply.key.name: reply.key for reply in given.replies()}
        if "check" in replies:
            return Returned(Outcome.DONE, "the module looked at it")
        if "write" in replies:
            call = ModuleCall(
                name="check", ask="look", module="module-1", passes=(replies["write"],)
            )
            return Returned(Outcome.CALL, "check it", call=call)
        return Returned(Outcome.CALL, "write it", call=ModelCall(name="write", ask="write"))

    flow.stages[Stage.MAKE].script = script
    flow.model.script = lambda placed: Reply(flow.model_actor, "some code")
    flow.run()
    assert [placed.passed for placed in flow.module.placed] == [("some code",)]


def test_rule_22_a_stage_sees_what_a_module_or_a_person_said(flow):
    flow.stages[Stage.INTAKE].calls_then_done(ModuleCall(name="a", ask="?", module="module-1"))
    flow.run()
    replies = flow.stages[Stage.INTAKE].given[-1].replies()
    assert [entry.reply.data for entry in replies] == ["a reply"]
