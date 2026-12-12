"""Rule 5: the flow runs one way. Acceptance gates Release; nothing returns to Decide."""

from dataclasses import replace
from itertools import product

import pytest

from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, Cancelled, Outcome
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.next_move import Finish, MoveTo, Stop, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedCancelledError
from tests.orchestrator.branch_moved.conftest import release_fails_once_with_the_fact

ORDER = list(Stage)


def place_at(flow, stage, **changes):
    place = Place(
        work=flow.work,
        stage=stage,
        round=1,
        arrived_at=flow.start,
        decided=Outcome.DONE,
        made=Outcome.DONE,
        accepted=True,
        door=Door.SOMEONE_ASKED,
        approved_by=Approval.THE_CLIENT,
    )
    return replace(place, **changes)


def answer(place, outcome, budget):
    try:
        return next_move(place, outcome, budget)
    except UnstatedCaseError as error:
        return error


@pytest.mark.parametrize(
    ("stage", "outcome", "accepted", "round"),
    list(product(Stage, Outcome, (True, False), (1, 2, 3))),
)
def test_rule_5_only_a_failed_round_goes_back_and_only_to_make(
    flow, stage, outcome, accepted, round
):
    place = place_at(flow, stage, accepted=accepted, round=round)
    then = answer(place, outcome, flow.budget)
    if not isinstance(then, MoveTo):
        assert isinstance(then, Wait | Stop | Finish | UnstatedCaseError)
        return
    if ORDER.index(then.stage) == ORDER.index(stage) + 1:
        assert then.round == round
        return
    if (stage, outcome) == (Stage.DECIDE, Outcome.NOTHING_NEEDED):
        assert (then.stage, then.round) == (ORDER[-1], round)
        assert then.accounts_for == tuple(ORDER[ORDER.index(Stage.DECIDE) + 1 : -1])
        return
    assert (then.stage, then.round) == (Stage.MAKE, round + 1)
    assert stage in (Stage.MAKE, Stage.VERIFY)
    assert outcome is Outcome.FAILED


@pytest.mark.parametrize(("stage", "outcome"), list(product(Stage, Outcome)))
def test_rule_5_nothing_returns_to_decide(flow, stage, outcome):
    then = answer(place_at(flow, stage), outcome, flow.budget)
    to_decide = isinstance(then, MoveTo) and then.stage is Stage.DECIDE
    assert to_decide is (
        stage is Stage.PROPOSE and outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED)
    )


def test_rule_5_work_visits_decide_once_whatever_fails_later(flow):
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    flow.run_accepted()
    assert [stage for stage, _ in flow.visits()].count(Stage.DECIDE) == 1


def test_rule_5_work_waits_before_release_until_it_is_accepted(flow):
    step = flow.run()
    assert step.kind is StepKind.WAITING
    assert "acceptance" in step.reason
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert flow.stages[Stage.RELEASE].given == []

    flow.accept()
    flow.run()
    assert (Stage.RELEASE, 1) in flow.visits()


def test_rule_5_the_acceptance_of_another_round_does_not_count(flow):
    flow.run_to(Stage.VERIFY)
    verify = flow.stages[Stage.VERIFY]
    verify.always(Outcome.FAILED)
    flow.step()
    flow.accept(round=1)
    verify.always(Outcome.DONE)
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)


def test_rule_5_an_acceptance_before_verify_is_done_does_not_count(flow):
    flow.run_to(Stage.MAKE)
    flow.accept(round=1)
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 1)


def test_rule_5_a_branch_move_goes_round_again_to_make_and_never_to_decide(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_accepted()
    assert flow.visits()[-2:] == [(Stage.MAKE, 2), (Stage.VERIFY, 2)]
    assert [stage for stage, _ in flow.visits()].count(Stage.DECIDE) == 1


@pytest.mark.parametrize("actor", ["warden", "instance", "module_actor", "model_actor"])
def test_rule_5_only_a_person_at_the_client_accepts(flow, actor):
    with pytest.raises(ValueError, match="can't be by"):
        Accepted(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=getattr(flow, actor),
            at=flow.start,
        )


@pytest.mark.parametrize("stage", [Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_rule_5_no_cancel_once_release_has_started(flow, stage):
    place = place_at(flow, stage, release_started=True)
    assert refusal_to_cancel(place) is CantCancel.RELEASE_STARTED


def test_rule_5_no_cancel_is_built_at_release(flow):
    with pytest.raises(ValueError, match="isn't Release"):
        Cancelled(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.client, at=flow.start)


def test_rule_5_the_record_keeps_no_cancel_at_watch_and_report_of_work_not_held(flow):
    """A cancel at Watch and report is of held work only, from the hold (D-156)."""
    cancel = Cancelled(
        work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.client, at=flow.start
    )
    with pytest.raises(RefusedCancelledError):
        flow.record.add(cancel)
    assert flow.of(Cancelled) == []


@pytest.mark.parametrize(
    ("stage", "kind", "then"),
    [
        (Stage.PROPOSE, StepKind.CANCELLED, []),
        (Stage.DECIDE, StepKind.CANCELLED, []),
        (Stage.MAKE, StepKind.FINISHED, [(Stage.WATCH_AND_REPORT, 1)]),
        (Stage.VERIFY, StepKind.FINISHED, [(Stage.WATCH_AND_REPORT, 1)]),
    ],
)
def test_rule_5_a_cancel_never_moves_the_work_backward(flow, stage, kind, then):
    """Before Make, the work stays where it stood. At Make or later, it moves on to Watch and report
    alone (D-148)."""
    flow.run_to(stage)
    visits = flow.visits()
    flow.record.add(Cancelled(work=flow.work, stage=stage, round=1, by=flow.client, at=flow.start))
    assert flow.run_accepted().kind is kind
    assert flow.visits() == visits + then
