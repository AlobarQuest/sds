"""One piece of work goes through the flow, with everything about it in the real record."""

from datetime import timedelta

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.conveyor import Orchestrator, StepKind
from sds.orchestrator.entries import Accepted, Moved, Outcome, Replied, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Stations
from sds.orchestrator.stop import Switch
from sds.record.samples import CLIENT, INSTANCE, MODEL, MODULE, NOON

CALLS = {
    Stage.DECIDE: (PersonCall(name="approve", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT),),
    Stage.MAKE: (
        ModelCall(name="write", ask="?"),
        ModuleCall(name="build", ask="?", module="module-1", may_act_on=("app",)),
    ),
    Stage.RELEASE: (ModuleCall(name="by hand", ask="?", module="not built"),),
}
END = (StepKind.FINISHED, StepKind.STOPPED, StepKind.REFUSED, StepKind.HELD)
FACTS = {
    DOOR.stage: (DOOR.said(Door.SOMEONE_ASKED),),
    APPROVED_BY.stage: (APPROVED_BY.said(Approval.THE_CLIENT),),
}


class Works:
    """Makes its calls in each round, then ends as `fails` says."""

    def __init__(self, stage, fails):
        self.stage = stage
        self.fails = fails

    def run(self, given):
        answered = {entry.name for entry in given.replies() if entry.round == given.round}
        for call in CALLS.get(self.stage, ()):
            if call.name not in answered:
                return Returned(Outcome.CALL, "a call", call=call)
        if (self.stage, given.round) in self.fails:
            return Returned(Outcome.FAILED, f"round {given.round} failed")
        names = ("app",) if self.stage is Stage.INTAKE else ()
        facts = FACTS.get(self.stage, ())
        return Returned(Outcome.DONE, f"{self.stage.value}: done", names=names, facts=facts)


class Says:
    def __init__(self, by):
        self.by = by

    def call(self, asked):
        acted_on = asked.call.may_act_on if isinstance(asked.call, ModuleCall) else ()
        return Reply(self.by, f"a reply to {asked.call.name}", acted_on=acted_on, cost=3)


class Clear:
    def ask(self, stage):
        return Switch.CLEAR


def orchestrator(record, fails=()):
    return Orchestrator(
        instance=INSTANCE,
        record=record,
        stages={stage: Works(stage, fails) for stage in Stage},
        stations=Stations(
            person=Says(CLIENT), model=Says(MODEL), modules={"module-1": Says(MODULE)}
        ),
        stop=Clear(),
        budget=Budget(attempts=10, cost=100),
        limits=TimeLimits({stage: timedelta(hours=1) for stage in Stage}),
        size_limit=3,
        wait=0,
    )


def accept(record, work, now):
    place = where_it_stands(work, record.entries(work))
    assert place is not None
    record.add(Accepted(work=work, stage=Stage.RELEASE, round=place.round, by=CLIENT, at=now))


def run(record, work, fails=(), after_each_step=lambda before, now: None):
    for number in range(200):
        now = NOON + timedelta(minutes=number)
        before = record.entries(work)
        step = orchestrator(record, fails).step(work, now)
        after_each_step(before, now)
        if step.kind is StepKind.WAITING:
            accept(record, work, now)
        if step.kind in END:
            return step.kind
    raise AssertionError("the work never ended")


FAILS = {
    "nothing fails": (),
    "a round fails at Verify": ((Stage.VERIFY, 1),),
    "a round fails at Make": ((Stage.MAKE, 1),),
    "two rounds fail": ((Stage.MAKE, 1), (Stage.VERIFY, 2)),
}
ROUNDS = {"nothing fails": 1, "two rounds fail": 3}


@pytest.mark.parametrize("name", FAILS)
def test_work_goes_from_intake_to_finished(record, work, name):
    assert run(record, work, FAILS[name]) is StepKind.FINISHED
    entries = record.entries(work)
    place = where_it_stands(work, entries)
    assert place is not None and place.finished
    assert place.round == ROUNDS.get(name, 2)
    assert {entry.stage for entry in entries if isinstance(entry, StageLine)} == set(Stage)
    assert {type(entry).__name__ for entry in entries} >= {"Moved", "Called", "Replied", "Accepted"}
    assert [e.stage for e in entries if isinstance(e, Moved)][:4] == list(Stage)[:4]
    (by_hand,) = [e for e in entries if isinstance(e, Replied) and e.stood_in_for]
    assert (by_hand.stood_in_for, by_hand.by) == ("not built", CLIENT)


def test_work_that_is_over_its_budget_stops(record, work):
    fails = tuple((Stage.VERIFY, round) for round in range(1, 20))
    assert run(record, work, fails) is StepKind.STOPPED
    before = record.entries(work)
    assert orchestrator(record, fails).step(work, NOON).kind is StepKind.STOPPED
    assert record.entries(work) == before


class AsItWas:
    """The real record, read as it was before a step."""

    def __init__(self, record, entries):
        self.record = record
        self.was = entries

    def entries(self, work):
        return self.was

    def add(self, entry):
        self.record.add(entry)


@pytest.mark.parametrize("name", FAILS)
def test_a_step_repeated_at_every_point_adds_nothing(record, work, name):
    """The step is run again as if its entries weren't there yet, and later."""
    repeated = []

    def repeat(before, now):
        added = record.entries(work)
        again = orchestrator(AsItWas(record, before), FAILS[name])
        again.step(work, now + timedelta(hours=5))
        assert record.entries(work) == added
        repeated.append(len(added) - len(before))

    assert run(record, work, FAILS[name], repeat) is StepKind.FINISHED
    added_by_steps = [e for e in record.entries(work) if not isinstance(e, Accepted)]
    assert sum(repeated) == len(added_by_steps)


class StopsAfter:
    """The real record, in a process that stops when an add has committed."""

    def __init__(self, record):
        self.record = record

    def entries(self, work):
        return self.record.entries(work)

    def add(self, entry):
        before = len(self.record.entries(entry.work))
        self.record.add(entry)
        if len(self.record.entries(entry.work)) > before:
            raise ConnectionError


@pytest.mark.parametrize("name", FAILS)
def test_a_process_that_stops_after_every_add_gives_the_same_record(record, work, name):
    assert run(record, f"{work}-whole", FAILS[name]) is StepKind.FINISHED
    for number in range(400):
        now = NOON + timedelta(minutes=number)
        try:
            step = orchestrator(StopsAfter(record), FAILS[name]).step(work, now)
        except ConnectionError:
            continue
        if step.kind is StepKind.FINISHED:
            break
        assert step.kind is StepKind.WAITING
        accept(record, work, now)
    whole = [entry.key[2:] for entry in record.entries(f"{work}-whole")]
    assert [entry.key[2:] for entry in record.entries(work)] == whole
