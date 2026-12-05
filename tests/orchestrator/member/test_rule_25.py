"""Rule 25: the work names the member its first entry names, so a module may act on that member,
and on no other."""

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import (
    Called,
    Outcome,
    Proposed,
    Replied,
    StageLine,
    Stopped,
)
from sds.orchestrator.kind_of_work import DOOR
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Given, Returned, contract_problems, given_to_a_stage
from sds.orchestrator.stages import Stage
from tests.orchestrator.member.conftest import (
    ANOTHER,
    FIRST_ENTRIES,
    MEMBER,
    happened,
    intake_calls,
    requested,
)
from tests.orchestrator.verify.conftest import version


def act_on(*names):
    return ModuleCall(name="act", ask="act", module="module-1", may_act_on=names)


def calling(call):
    return Returned(Outcome.CALL, "a module is called", call=call)


def line(flow, stage, names=(), facts=()):
    return StageLine(
        work=flow.work,
        stage=stage,
        round=1,
        by=flow.instance,
        at=flow.start,
        outcome=Outcome.DONE,
        line="done",
        names=names,
        facts=facts,
    )


def test_rule_25_the_work_names_its_first_entrys_member_through_each_door(flow, door):
    given = Given(flow.work, Stage.MAKE, 1, (FIRST_ENTRIES[door](flow),))
    assert given.named() == {MEMBER}


def test_rule_25_the_member_is_named_beside_intakes_and_proposes_names(flow, door):
    entries = (
        FIRST_ENTRIES[door](flow),
        line(flow, Stage.INTAKE, names=("app",)),
        line(flow, Stage.PROPOSE, names=("database",)),
    )
    assert Given(flow.work, Stage.MAKE, 1, entries).named() == {MEMBER, "app", "database"}


def test_rule_25_another_works_first_entry_names_nothing(flow, door):
    other = FIRST_ENTRIES[door](flow, work="work-2", member=ANOTHER)
    assert Given(flow.work, Stage.MAKE, 1, (other,)).named() == frozenset()
    entries = (other, FIRST_ENTRIES[door](flow))
    assert Given(flow.work, Stage.MAKE, 1, entries).named() == {MEMBER}


def test_rule_25_a_second_first_entry_leaves_the_work_naming_no_member(flow):
    for entries in (
        (requested(flow), requested(flow, member=ANOTHER)),
        (requested(flow), happened(flow)),
        (happened(flow), happened(flow, member=ANOTHER)),
    ):
        assert Given(flow.work, Stage.MAKE, 1, entries).named() == frozenset()


def test_rule_25_a_member_named_anywhere_else_names_nothing(flow):
    entries = (
        line(flow, Stage.INTAKE, facts=(DOOR.name, ANOTHER), names=()),
        Proposed(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.model_actor,
            at=flow.start,
            number=1,
            version=version(),
        ),
        Replied(
            work=flow.work,
            stage=Stage.MAKE,
            round=1,
            by=flow.module_actor,
            at=flow.start,
            call_name="act",
            reply=Reply(flow.module_actor, data=ANOTHER),
        ),
    )
    assert Given(flow.work, Stage.MAKE, 1, entries).named() == frozenset()


def test_rule_25_a_call_on_the_member_meets_the_contract_and_one_on_another_does_not(started):
    started.step()
    entries = started.record.entries(started.work)
    place = where_it_stands(started.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)

    assert contract_problems(given, calling(act_on(MEMBER))) == ()
    assert contract_problems(given, calling(act_on(ANOTHER))) == (
        "its module may act on something the work doesn't name",
    )


def test_rule_25_the_conveyor_places_a_call_on_the_member(started, door):
    intake_calls(started, door, act_on(MEMBER))
    started.module.script = lambda placed: Reply(started.module_actor, acted_on=(MEMBER,))
    started.run_to(Stage.PROPOSE)
    assert [placed.call for placed in started.module.placed] == [act_on(MEMBER)]
    assert len(started.of(Replied)) == 1
    assert started.of(Stopped) == []


def test_rule_25_the_conveyor_refuses_a_call_on_another_member(started, door):
    intake_calls(started, door, act_on(ANOTHER))
    step = started.run()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert started.module.placed == []
    assert started.of(Called) == []


def test_rule_25_a_module_that_acted_on_another_member_stops_the_work(started, door):
    intake_calls(started, door, act_on(MEMBER))
    started.module.script = lambda placed: Reply(started.module_actor, acted_on=(ANOTHER,))
    step = started.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert len(started.of(Stopped)) == 1
    assert started.of(Replied) == []
