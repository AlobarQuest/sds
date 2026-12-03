"""Rule 21, the conveyor's part: every stage has a limit, and any step can be run again."""

from datetime import datetime, timedelta

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModuleCall, PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import (
    Accepted,
    Called,
    Cancelled,
    ConflictError,
    Moved,
    Outcome,
    Replied,
    StageLine,
    Stopped,
)
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

HOUR = timedelta(hours=1)
MOMENT = timedelta(microseconds=1)


@pytest.mark.parametrize("stage", Stage)
def test_rule_21_work_past_its_stages_limit_answers_that_it_is(flow, stage):
    flow.run_to(stage)
    assert flow.orchestrator.past_limit(flow.work, flow.start + HOUR) is None
    past = flow.orchestrator.past_limit(flow.work, flow.start + HOUR + MOMENT)
    assert past is not None
    assert (past.work, past.stage, past.limit, past.since) == (flow.work, stage, HOUR, flow.start)


@pytest.mark.parametrize("stage", Stage)
def test_rule_21_each_stage_has_its_own_limit(flow, stage):
    limits = {each: HOUR * 10 for each in Stage}
    flow.limits = TimeLimits(limits | {stage: HOUR})
    flow.run_to(stage)
    assert flow.orchestrator.past_limit(flow.work, flow.start + 2 * HOUR) is not None


def test_rule_21_the_wait_is_measured_from_when_the_work_arrived(flow):
    flow.run_to(Stage.PROPOSE)
    flow.now = flow.start + 2 * HOUR
    flow.run_to(Stage.DECIDE)
    assert flow.orchestrator.past_limit(flow.work, flow.now + HOUR) is None


def test_rule_21_trying_again_does_not_restart_the_clock(flow):
    flow.stages[Stage.INTAKE].calls_then_done(PersonCall(name="a", ask="?", of=ActorKind.WARDEN))
    flow.person.script = lambda placed: None
    flow.run()
    flow.now = flow.start + 2 * HOUR
    flow.run()
    assert flow.orchestrator.past_limit(flow.work, flow.now) is not None


def test_rule_21_work_that_waits_for_acceptance_has_a_limit(flow):
    assert flow.run().kind is StepKind.WAITING
    assert flow.orchestrator.past_limit(flow.work, flow.start + 2 * HOUR) is not None


def test_rule_21_work_that_is_held_by_the_stop_has_a_limit(flow):
    flow.run_to(Stage.MAKE)
    flow.stop.script = lambda stage: None
    assert flow.run().kind is StepKind.HELD
    assert flow.orchestrator.past_limit(flow.work, flow.start + 2 * HOUR) is not None


def test_rule_21_finished_work_is_not_waiting(flow):
    flow.run_accepted()
    assert flow.orchestrator.past_limit(flow.work, flow.start + 100 * HOUR) is None


def test_rule_21_the_limit_of_work_that_is_not_here_is_not_answered(flow):
    with pytest.raises(ValueError, match="work-1"):
        flow.orchestrator.past_limit(flow.work, flow.start)


@pytest.mark.parametrize("now", [datetime(2026, 1, 1), datetime.min])
def test_rule_21_a_time_without_a_zone_is_refused(flow, now):
    flow.run_to(Stage.INTAKE)
    with pytest.raises(ValueError, match="time zone"):
        flow.orchestrator.past_limit(flow.work, now)
    with pytest.raises(ValueError, match="time zone"):
        flow.orchestrator.step(flow.work, now)


def test_rule_21_a_time_before_the_arrival_is_not_answered_as_fine(flow):
    flow.run_to(Stage.INTAKE)
    with pytest.raises(ValueError, match="before"):
        flow.orchestrator.past_limit(flow.work, flow.start - MOMENT)


def test_rule_21_every_refusal_and_stop_is_an_alert(flow):
    flow.stages[Stage.INTAKE].always(Outcome.FAILED)
    step = flow.run()
    assert step.kind is StepKind.REFUSED
    assert step.alert


def test_rule_21_every_step_can_be_run_again_and_adds_nothing_twice(flow):
    """Go back to each point the record passed through: the work ends with the same record."""
    flow.stages[Stage.INTAKE].script = lambda given: Returned(Outcome.DONE, "a", names=("thing",))
    flow.stages[Stage.PROPOSE].calls_then_done(
        ModuleCall(name="b", ask="?", module="module-1", may_act_on=("thing",))
    )
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.FAILED if given.round == 1 else Outcome.DONE, f"round {given.round}"
    )
    flow.run_accepted()
    whole = list(flow.record.kept)
    assert {type(entry) for entry in whole} == {Moved, StageLine, Called, Replied, Accepted}
    for length in range(len(whole)):
        flow.record.kept = whole[:length]
        flow.now = flow.start + timedelta(minutes=length)
        flow.run_accepted()
        assert flow.record.kept == whole


@pytest.mark.parametrize("failing", [Stage.MAKE, Stage.VERIFY])
def test_rule_21_the_steps_of_a_stop_can_be_run_again_too(flow, failing):
    flow.stages[failing].always(Outcome.FAILED)
    flow.run()
    whole = list(flow.record.kept)
    for length in range(len(whole)):
        flow.record.kept = whole[:length]
        flow.run()
        assert flow.record.kept == whole


def test_rule_21_a_call_that_was_not_answered_is_placed_again_as_the_same_call(flow):
    flow.stages[Stage.INTAKE].calls_then_done(ModuleCall(name="a", ask="?", module="module-1"))
    flow.module.script = lambda placed: None
    for _ in range(5):
        flow.run()
    assert len(flow.module.placed) == 5
    assert len(set(flow.module.placed)) == 1


def test_rule_21_a_stage_that_has_its_line_is_not_run_again(flow):
    flow.run_to(Stage.VERIFY)
    flow.step()
    for _ in range(5):
        flow.run()
    assert len(flow.stages[Stage.VERIFY].given) == 1


def test_rule_21_the_same_entry_again_is_a_repeat_whenever_it_is_added(flow):
    flow.run()
    count = len(flow.record.kept)
    for entry in list(flow.record.kept):
        flow.record.add(entry)
    assert len(flow.record.kept) == count


def test_rule_21_a_different_entry_in_the_same_place_is_refused(flow):
    flow.run()
    first = flow.of(StageLine)[0]
    other = StageLine(
        work=first.work,
        stage=first.stage,
        round=first.round,
        by=first.by,
        at=first.at,
        outcome=Outcome.FAILED,
        line="another line",
    )
    with pytest.raises(ConflictError, match="Intake"):
        flow.record.add(other)


def test_rule_21_stopped_work_stays_stopped_and_still_alerts(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    steps = [flow.run_accepted() for _ in range(3)]
    assert len(flow.of(Stopped)) == 1
    assert {step.kind for step in steps} == {StepKind.STOPPED}
    assert all(step.alert for step in steps)


def test_rule_21_stopped_work_is_still_past_its_limit(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    assert flow.run().kind is StepKind.STOPPED
    assert flow.orchestrator.past_limit(flow.work, flow.start + 2 * HOUR) is not None


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.DECIDE, Stage.VERIFY])
def test_rule_21_cancelled_work_is_not_waiting(flow, stage):
    flow.run_to(stage)
    flow.record.add(Cancelled(work=flow.work, stage=stage, round=1, by=flow.client, at=flow.start))
    assert flow.orchestrator.past_limit(flow.work, flow.start + 100 * HOUR) is None
