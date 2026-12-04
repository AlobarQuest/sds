from dataclasses import replace

import pytest

from sds.orchestrator import conveyor
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.conveyor import StageRaisedError, StationRaisedError, StepKind
from sds.orchestrator.entries import Accepted, Moved, Outcome, Replied, StageLine
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedReplyError


def test_a_stage_that_is_not_joined_is_refused_by_name(flow):
    del flow.stages[Stage.DECIDE]
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert "Decide isn't joined" in step.reason


def test_a_stage_joined_under_another_name_is_refused(flow):
    flow.stages[Stage.DECIDE] = flow.stages[Stage.MAKE]
    with pytest.raises(ValueError, match="Decide"):
        flow.orchestrator


def test_a_stage_that_raises_is_named_and_adds_nothing(flow):
    def script(given):
        raise OSError("why")

    flow.run_to(Stage.MAKE)
    before = list(flow.record.kept)
    flow.stages[Stage.MAKE].script = script
    with pytest.raises(StageRaisedError, match="Make") as raised:
        flow.step()
    assert isinstance(raised.value.__cause__, OSError)
    assert flow.record.kept == before


def test_a_station_that_raises_is_named_with_its_stage_and_can_be_called_again(flow):
    def script(placed):
        raise OSError("why")

    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.run_to(Stage.MAKE)
    flow.step()
    flow.module.script = script
    with pytest.raises(StationRaisedError, match="build at Make") as raised:
        flow.step()
    assert isinstance(raised.value.__cause__, OSError)
    flow.module.script = lambda placed: Reply(flow.module_actor)
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_a_model_call_is_refused_when_there_is_no_model(flow):
    flow.model = None
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert "write at Make" in step.reason


def test_a_module_that_is_gone_after_it_was_called_is_refused(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.module.script = lambda placed: None
    flow.run()
    flow.modules = {}
    assert flow.run().kind is StepKind.REFUSED
    assert flow.person.placed == []


def test_a_reply_from_an_actor_the_call_doesnt_allow_is_refused_by_the_record(flow, monkeypatch):
    # The record checks a reply wherever it comes from. Passing over the orchestrator's own check
    # leaves the record's check as the only one.
    monkeypatch.setattr(conveyor, "reply_problem", lambda asked, reply: None)
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.module.script = lambda placed: Reply(flow.model_actor)
    flow.run_to(Stage.MAKE)
    flow.step()
    before = list(flow.record.kept)
    with pytest.raises(RefusedReplyError, match="a model"):
        flow.step()
    assert flow.record.kept == before


@pytest.mark.parametrize("reply", [Reply, "done", True, 1, {"by": "module"}])
def test_something_that_is_not_a_reply_stops_the_work(flow, reply):
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.module.script = lambda placed: reply
    assert flow.run().kind is StepKind.STOPPED
    assert flow.of(Replied) == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"by": "module-1"},
        {"data": None},
        {"data": b"x"},
        {"acted_on": "app"},
        {"acted_on": ["app"]},
        {"deleted": (1,)},
    ],
)
def test_a_reply_with_a_wrong_part_stops_the_work_and_is_not_repeated(flow, wrong):
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.module.script = lambda placed: replace(Reply(flow.module_actor), **wrong)
    step = flow.run()
    assert step.kind is StepKind.STOPPED
    assert str(list(wrong.values())[0]) not in step.reason


def test_a_call_waits_for_its_reply(flow):
    flow.stages[Stage.DECIDE].calls_then_done(
        PersonCall(name="approve", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)
    )
    flow.person.script = lambda placed: None
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.WAITING, True)
    assert "approve" in step.reason
    flow.person.script = lambda placed: Reply(flow.client, "yes")
    assert flow.run_accepted().kind is StepKind.FINISHED


@pytest.mark.parametrize(
    ("stage", "call"),
    [
        (Stage.DECIDE, ModelCall(name="ask", ask="?")),
        (Stage.DECIDE, ModuleCall(name="ask", ask="?", module="module-1")),
        (Stage.DECIDE, PersonCall(name="ask", ask="?", of=ActorKind.WARDEN)),
        (Stage.MAKE, PersonCall(name="ask", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)),
    ],
    ids=["a model at Decide", "a module at Decide", "the Warden at Decide", "the client at Make"],
)
def test_a_wait_on_any_other_call_isnt_an_alert(flow, stage, call):
    flow.stages[stage].calls_then_done(call)
    for station in (flow.model, flow.module, flow.person):
        station.script = lambda placed: None
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.WAITING, False)
    assert flow.visits()[-1][0] is stage


def test_a_wait_for_acceptance_isnt_an_alert(flow):
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.WAITING, False)
    assert flow.visits()[-1][0] is Stage.VERIFY


def test_a_call_in_one_round_is_not_the_call_of_another(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)

    def script(given):
        if [reply for reply in given.replies() if reply.round == given.round]:
            return Returned(Outcome.DONE, "made")
        call = ModuleCall(name="build", ask="?", module="module-1")
        return Returned(Outcome.CALL, "build", call=call)

    flow.stages[Stage.MAKE].script = script
    flow.run()
    assert [placed.round for placed in flow.module.placed] == [1, 2, 3]


def test_where_work_stands_is_not_read_from_other_work(flow):
    flow.step()
    with pytest.raises(ValueError, match="another"):
        where_it_stands("another", flow.record.kept)


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        ({"work": " "}, "work"),
        ({"work": None}, "work"),
        ({"stage": "Intake"}, "stage"),
        ({"round": 0}, "round"),
        ({"round": True}, "round"),
        ({"at": None}, "time zone"),
    ],
)
def test_an_entry_with_a_wrong_part_is_refused(flow, wrong, said):
    right = dict(work=flow.work, stage=Stage.INTAKE, round=1, by=flow.instance, at=flow.start)
    with pytest.raises(ValueError, match=said):
        Moved(**(right | wrong))


@pytest.mark.parametrize("outcome", [Outcome.CALL, None, "done"])
def test_a_stages_line_holds_an_outcome_that_ends_the_stage(flow, outcome):
    with pytest.raises(ValueError, match="outcome"):
        StageLine(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=flow.instance,
            at=flow.start,
            outcome=outcome,
            line="x",
        )


def test_an_acceptance_is_at_release(flow):
    with pytest.raises(ValueError, match="Release"):
        Accepted(work=flow.work, stage=Stage.VERIFY, round=1, by=flow.client, at=flow.start)
