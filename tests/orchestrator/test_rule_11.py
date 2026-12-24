"""Rule 11, the conveyor's part: no entry without one of the five kinds of actor."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Entry, Moved, Outcome, Replied, StageLine, Stopped
from sds.orchestrator.exposures import Exposed, MarkedRotated, ToldOfExposure
from sds.orchestrator.stages import Stage
from sds.record.record_backups import RecordBackedUp
from sds.record.works_deleted import WorkDeleted


def test_rule_11_there_are_five_kinds_of_actor():
    assert [kind.value for kind in ActorKind] == [
        "a person at the client",
        "the Warden",
        "an instance",
        "a module",
        "a model",
    ]


@pytest.mark.parametrize("kind", ["the Warden", "a person", "", None, 1])
def test_rule_11_nothing_else_is_an_actor(kind):
    with pytest.raises(ValueError, match="kind of actor"):
        Actor(kind, "someone")


@pytest.mark.parametrize("name", ["", "  ", None])
def test_rule_11_an_actor_has_a_name(name):
    with pytest.raises(ValueError, match="name"):
        Actor(ActorKind.WARDEN, name)


@pytest.mark.parametrize("by", ["the Warden", None, ActorKind.WARDEN])
def test_rule_11_an_entry_refuses_anything_that_is_not_an_actor(flow, by):
    with pytest.raises(ValueError, match="actor"):
        Moved(work=flow.work, stage=Stage.INTAKE, round=1, by=by, at=flow.start)


@pytest.mark.parametrize("by", ["client", "warden", "module_actor", "model_actor"])
@pytest.mark.parametrize(
    ("kind", "more"),
    [
        (Moved, {}),
        (Stopped, {"reason": "why"}),
        (StageLine, {"outcome": Outcome.DONE, "line": "done"}),
    ],
)
def test_rule_11_only_the_instance_moves_stops_or_ends_a_stage(flow, kind, more, by):
    with pytest.raises(ValueError, match="can't be by"):
        kind(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=getattr(flow, by),
            at=flow.start,
            **more,
        )


def test_rule_11_the_instance_is_named_on_what_the_conveyor_does(flow):
    flow.stages[Stage.INTAKE].calls_then_done(PersonCall(name="ask", ask="?", of=ActorKind.WARDEN))
    flow.person.by = flow.warden
    flow.run()
    conveyors = [e for e in flow.record.kept if type(e) in (Moved, StageLine, Called)]
    assert conveyors
    assert {entry.by for entry in conveyors} == {flow.instance}


@pytest.mark.parametrize(
    ("station", "by", "call"),
    [
        ("person", "client", PersonCall(name="a", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)),
        ("person", "warden", PersonCall(name="a", ask="?", of=ActorKind.WARDEN)),
        ("model", "model_actor", ModelCall(name="a", ask="?")),
        ("module", "module_actor", ModuleCall(name="a", ask="?", module="module-1")),
    ],
)
def test_rule_11_a_reply_names_whoever_gave_it(flow, station, by, call):
    actor = getattr(flow, by)
    flow.stages[Stage.INTAKE].calls_then_done(call)
    getattr(flow, station).by = actor
    flow.run()
    assert [entry.by for entry in flow.of(Replied)] == [actor]


@pytest.mark.parametrize(
    ("station", "call"),
    [
        ("person", PersonCall(name="a", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)),
        ("person", PersonCall(name="a", ask="?", of=ActorKind.WARDEN)),
        ("model", ModelCall(name="a", ask="?")),
        ("module", ModuleCall(name="a", ask="?", module="module-1")),
    ],
)
def test_rule_11_a_reply_from_another_kind_of_actor_stops_the_work(flow, station, call):
    flow.stages[Stage.INTAKE].calls_then_done(call)
    flow.run_to(Stage.INTAKE)
    right = {
        ModelCall: ActorKind.MODEL,
        ModuleCall: ActorKind.MODULE,
        PersonCall: getattr(call, "of", None),
    }[type(call)]
    for kind in ActorKind:
        if kind is right:
            continue
        getattr(flow, station).script = lambda placed, kind=kind: Reply(Actor(kind, "x"), "data")
        flow.record.kept = []
        step = flow.run()
        assert step.kind is StepKind.STOPPED
        assert step.alert
        assert flow.of(Replied) == []


@pytest.mark.parametrize("instance", ["instance-1", None, Actor(ActorKind.WARDEN, "the Warden")])
def test_rule_11_the_orchestrator_acts_as_an_instance(flow, instance):
    flow.instance = instance
    with pytest.raises(ValueError, match="instance"):
        flow.orchestrator


def test_rule_11_every_kind_of_entry_says_which_actors_it_accepts():
    kinds = Entry.__subclasses__()
    assert {Exposed, MarkedRotated, RecordBackedUp, ToldOfExposure, WorkDeleted} <= set(kinds)
    assert len(kinds) == 34
    assert all(kind.by_whom and kind.by_whom <= set(ActorKind) for kind in kinds)


def test_rule_11_the_actor_is_part_of_what_an_entry_is(flow):
    entry = Moved(work=flow.work, stage=Stage.INTAKE, round=1, by=flow.instance, at=flow.start)
    other = replace(entry, by=Actor(ActorKind.INSTANCE, "another"))
    assert entry != other


def test_rule_11_a_replys_entry_names_whoever_replied(flow):
    with pytest.raises(ValueError, match="whoever replied"):
        Replied(
            work=flow.work,
            stage=Stage.DECIDE,
            round=1,
            by=flow.client,
            at=flow.start,
            call_name="approve",
            reply=Reply(flow.model_actor, "yes"),
        )
