"""Rule 37, the conveyor's part: a fixed number of attempts and a fixed cost, both enforced."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Replied, Stopped
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage


def rounds(flow, stage):
    return [round for at, round in flow.visits() if at is stage]


@pytest.mark.parametrize("attempts", [1, 2, 3, 7])
@pytest.mark.parametrize("failing", [Stage.MAKE, Stage.VERIFY])
def test_rule_37_failed_rounds_stop_at_the_number_of_attempts(flow, failing, attempts):
    flow.budget = Budget(attempts=attempts, cost=100)
    flow.stages[failing].always(Outcome.FAILED)
    step = flow.run_accepted()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert rounds(flow, Stage.MAKE) == list(range(1, attempts + 1))
    assert len(flow.of(Stopped)) == 1


def test_rule_37_the_last_attempt_can_succeed(flow):
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.DONE if given.round == 3 else Outcome.FAILED, "checked"
    )
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_rule_37_every_round_is_on_the_same_work(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    flow.run_accepted()
    assert {entry.work for entry in flow.record.kept} == {flow.work}


def calls_forever(flow, cost):
    def script(given):
        name = f"write {len(given.replies())}"
        return Returned(Outcome.CALL, "again", call=ModelCall(name=name, ask="write"))

    flow.stages[Stage.MAKE].script = script
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=cost)


def test_rule_37_a_models_calls_stop_at_the_number_of_attempts(flow):
    calls_forever(flow, cost=0)
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert len(flow.model.placed) == 3


def test_rule_37_attempts_are_counted_across_rounds(flow):
    flow.budget = Budget(attempts=2, cost=100)

    def script(given):
        wrote = [r for r in given.replies() if r.round == given.round]
        if wrote:
            return Returned(Outcome.DONE, "made")
        return Returned(Outcome.CALL, "write", call=ModelCall(name="write", ask="write"))

    flow.stages[Stage.MAKE].script = script
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    assert flow.run().kind is StepKind.STOPPED
    assert len(flow.model.placed) == 2


@pytest.mark.parametrize(("cost", "calls"), [(100, 1), (99, 2), (50, 2), (49, 3)])
def test_rule_37_a_models_calls_stop_when_the_cost_is_used(flow, cost, calls):
    flow.budget = Budget(attempts=10, cost=100)
    calls_forever(flow, cost=cost)
    assert flow.run().kind is StepKind.STOPPED
    assert len(flow.model.placed) == calls


def test_rule_37_a_model_is_told_what_is_left_to_spend(flow):
    calls_forever(flow, cost=30)
    flow.run()
    assert [placed.cost_limit for placed in flow.model.placed] == [100, 70, 40]


def test_rule_37_a_model_that_spent_more_than_was_left_stops_the_work(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=101)
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert [entry.reply.cost for entry in flow.of(Replied)] == [101]


def test_rule_37_spending_exactly_what_was_left_is_within_the_budget(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=100)
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_rule_37_a_round_does_not_start_when_a_model_has_used_the_cost(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=100)
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    assert flow.run().kind is StepKind.STOPPED
    assert rounds(flow, Stage.MAKE) == [1]


@pytest.mark.parametrize("cost", [-1, None, True, 1.5, "1", float("nan")])
def test_rule_37_a_reply_whose_cost_cannot_be_counted_stops_the_work(flow, cost):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=cost)
    step = flow.run()
    assert (step.kind, step.alert) == (StepKind.STOPPED, True)
    assert flow.of(Replied) == []


def test_rule_37_a_call_that_was_not_answered_is_one_attempt_however_often_it_is_placed(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: None
    for _ in range(5):
        assert flow.run().kind is StepKind.WAITING
    assert len(flow.of(Called)) == 1


def test_rule_37_work_with_no_model_is_bounded_by_attempts_and_not_by_cost(flow):
    flow.budget = Budget(attempts=3, cost=0)
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    flow.run_accepted()
    assert rounds(flow, Stage.MAKE) == [1, 2, 3]


def test_rule_37_a_larger_budget_does_not_start_stopped_work_again(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    flow.run()
    flow.budget = Budget(attempts=10, cost=100)
    assert flow.run().kind is StepKind.STOPPED
    assert rounds(flow, Stage.MAKE) == [1, 2, 3]


@pytest.mark.parametrize("spent", [100, 101])
def test_rule_37_a_round_with_no_model_calls_and_a_spent_cost_is_refused(spent):
    place = Place(
        work="w",
        stage=Stage.VERIFY,
        round=1,
        arrived_at=datetime(2026, 12, 18, tzinfo=UTC),
        model_calls=0,
        cost=spent,
    )
    assert Budget(attempts=3, cost=100).refuses_a_round(place) is not None
