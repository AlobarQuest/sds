"""Rule 25, the conveyor's part: a module is told what it may act on, and that is all it may."""

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Replied, StageLine, Stopped
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage


def module_call(**more):
    return ModuleCall(name="act", ask="act", module="module-1", **more)


@pytest.fixture
def named(flow):
    flow.stages[Stage.PROPOSE].script = lambda given: Returned(
        Outcome.DONE, "a proposal", names=("app", "database")
    )
    return flow


def test_rule_25_a_module_is_told_exactly_what_it_may_act_on(named):
    call = module_call(may_act_on=("app", "database"), may_delete=("database",))
    named.stages[Stage.MAKE].calls_then_done(call)
    named.run()
    placed = named.module.placed[0]
    assert (placed.work, placed.call) == (named.work, call)


@pytest.mark.parametrize("may_act_on", [("other",), ("app", "other"), ("App",), ("app*",), ("",)])
def test_rule_25_a_call_on_something_the_work_does_not_name_is_not_placed(named, may_act_on):
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=may_act_on))
    step = named.run()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert named.module.placed == []
    assert named.of(Called) == []


@pytest.mark.parametrize("stage", [s for s in Stage if s not in (Stage.INTAKE, Stage.PROPOSE)])
def test_rule_25_no_stage_after_propose_adds_to_what_the_work_names(named, stage):
    named.stages[stage].script = lambda given: Returned(Outcome.DONE, "done", names=("other",))
    assert named.run_accepted().kind is StepKind.REFUSED


def test_rule_25_what_is_deleted_is_also_acted_on(named):
    named.stages[Stage.MAKE].calls_then_done(
        module_call(may_act_on=("app",), may_delete=("database",))
    )
    assert named.run().kind is StepKind.REFUSED
    assert named.module.placed == []


def test_rule_25_what_will_be_deleted_is_in_the_record_before_the_module_is_called(named):
    call = module_call(may_act_on=("app",), may_delete=("app",))
    named.stages[Stage.MAKE].calls_then_done(call)
    seen = []

    def script(placed):
        seen.extend(entry.call for entry in named.of(Called))
        return Reply(named.module_actor, acted_on=("app",), deleted=("app",))

    named.module.script = script
    named.run()
    assert seen == [call]


@pytest.mark.parametrize(
    "reply",
    [
        {"acted_on": ("database",)},
        {"acted_on": ("app", "database")},
        {"deleted": ("app",), "acted_on": ("app",)},
        {"deleted": ("database",)},
    ],
)
def test_rule_25_a_module_that_acted_on_anything_else_stops_the_work(named, reply):
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=("app",)))
    named.module.script = lambda placed: Reply(named.module_actor, **reply)
    step = named.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert len(named.of(Stopped)) == 1


def test_rule_25_a_module_that_acted_on_what_was_named_goes_on(named):
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=("app",), may_delete=("app",)))
    named.module.script = lambda placed: Reply(
        named.module_actor, acted_on=("app",), deleted=("app",)
    )
    named.run()
    assert len(named.of(Replied)) == 1
    assert named.of(Stopped) == []


@pytest.mark.parametrize("who", ["client", "warden"])
def test_rule_25_a_person_who_stands_in_is_told_the_same_and_the_entry_says_so(named, who):
    named.modules = {}
    named.person.by = getattr(named, who)
    call = module_call(may_act_on=("app",))
    named.stages[Stage.MAKE].calls_then_done(call)
    named.run()
    assert [placed.call for placed in named.person.placed] == [call]
    assert [(e.by, e.stood_in_for) for e in named.of(Replied)] == [(named.person.by, "module-1")]


def test_rule_25_a_person_who_stands_in_acts_only_on_what_was_named(named):
    named.modules = {}
    named.person.script = lambda placed: Reply(named.client, acted_on=("database",))
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=("app",)))
    assert named.run().kind is StepKind.STOPPED


def test_rule_25_a_module_that_is_built_is_not_stood_in_for(named):
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=("app",)))
    named.run()
    assert named.person.placed == []
    assert [entry.stood_in_for for entry in named.of(Replied)] == [None]


def test_rule_25_a_person_who_was_asked_keeps_the_call_when_the_module_is_built(named):
    named.modules = {}
    named.person.script = lambda placed: None
    named.stages[Stage.MAKE].calls_then_done(module_call(may_act_on=("app",)))
    named.run()
    assert [entry.stands_in_for for entry in named.of(Called)] == ["module-1"]

    named.modules = {"module-1": named.module}
    named.person.script = lambda placed: Reply(named.warden, acted_on=("app",))
    named.run()
    assert named.module.placed == []
    assert [(e.by, e.stood_in_for) for e in named.of(Replied)] == [(named.warden, "module-1")]


def test_rule_25_names_in_the_record_count_only_from_intake_and_propose(named):
    lines = [
        StageLine(
            work=named.work,
            stage=stage,
            round=1,
            by=named.instance,
            at=named.start,
            outcome=Outcome.DONE,
            line="done",
            names=(stage.value,),
        )
        for stage in Stage
    ]
    given = Given(named.work, Stage.RELEASE, 1, tuple(lines))
    assert given.named() == {"Intake", "Propose"}
