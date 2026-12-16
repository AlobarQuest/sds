"""Rule 21 at Decide: waiting for the client adds no line, a step run again while it waits adds
nothing, every step run again later adds nothing twice, after an approval or a refusal, and the
stage's time limit applies."""

from datetime import timedelta

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Answered, Called, StageLine
from sds.orchestrator.stages import Stage


def test_rule_21_waiting_for_the_client_adds_no_line_and_asks_again_safely(flow, deciding):
    deciding.to_decide()
    assert flow.step().kind is StepKind.RAN
    whole = list(flow.record.kept)
    for minutes in (1, 30, 60):
        flow.now = flow.start + timedelta(minutes=minutes)
        step = flow.step()
        assert step.kind is StepKind.WAITING
        assert flow.record.kept == whole
    assert [e for e in flow.of(StageLine) if e.stage is Stage.DECIDE] == []
    assert len([entry for entry in flow.of(Called) if entry.stage is Stage.DECIDE]) == 1
    assert len(flow.person.placed) == 3


def test_rule_21_work_that_waits_for_the_client_too_long_is_past_its_limit(flow, deciding):
    deciding.to_decide()
    flow.step()
    flow.step()
    within = flow.orchestrator.past_limit(flow.work, flow.now + flow.limits.of(Stage.DECIDE))
    assert within is None
    later = flow.now + flow.limits.of(Stage.DECIDE) + timedelta(seconds=1)
    past = flow.orchestrator.past_limit(flow.work, later)
    assert past is not None
    assert past.stage is Stage.DECIDE


def step_to_make(flow):
    for _ in range(10):
        if flow.visits()[-1][0] is Stage.MAKE:
            return
        flow.step()
    raise AssertionError("the work never reached Make")


@pytest.mark.parametrize("answer_first", [True, False])
def test_rule_21_each_step_after_the_answer_run_again_later_adds_nothing(
    flow, deciding, answer_first
):
    deciding.to_decide()
    if not answer_first:
        flow.step()
        flow.step()
    deciding.answer()
    step_to_make(flow)
    whole = list(flow.record.kept)
    [answered] = flow.of(Answered)
    for length in range(whole.index(answered) + 1, len(whole)):
        flow.record.kept = whole[:length]
        flow.now = flow.start + timedelta(minutes=length + 1)
        step_to_make(flow)
        assert flow.record.kept == whole


@pytest.mark.parametrize("answer_first", [True, False])
def test_rule_21_each_step_after_a_refusal_run_again_later_adds_nothing(
    flow, deciding, answer_first
):
    """Each cut ends before a step after the refusal; the last cut is the finished work."""
    deciding.to_decide()
    if not answer_first:
        flow.step()
        flow.step()
    deciding.answer(Answer.REFUSE)
    assert flow.run().kind is StepKind.FINISHED
    whole = list(flow.record.kept)
    [answered] = flow.of(Answered)
    for length in range(whole.index(answered) + 1, len(whole) + 1):
        flow.record.kept = whole[:length]
        flow.now = flow.start + timedelta(minutes=length + 1)
        assert flow.run().kind is StepKind.FINISHED
        assert flow.record.kept == whole


@pytest.mark.parametrize("reminder", [timedelta(hours=1), timedelta(hours=2), timedelta(0)])
def test_rule_21_an_orchestrator_with_a_reminder_not_below_decides_limit_is_refused(flow, reminder):
    flow.decide_reminder_after = reminder
    with pytest.raises(ValueError, match="reminder at Decide"):
        flow.orchestrator
