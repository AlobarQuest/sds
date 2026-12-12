"""The Warden's lift as it arrives (HQ decisions D-128 and D-156): it's written at the stage and
round of the work's `Held` entry, by the Warden the login checker names, and it's refused, by name
and adding nothing, for work that isn't held, for work held but not rolled back, for a hold already
lifted, for a lift that names another round's hold, and for held work that was closed or cancelled,
whose lift isn't built yet. A round that isn't a whole number from 1 is refused as not a whole
request, after the token is checked."""

import secrets
from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Cancelled, Held, Lifted
from sds.orchestrator.lift_the_hold import CantLift, LiftArrival, lift_the_hold, refusal_to_lift
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken, Spy
from tests.orchestrator.lift.conftest import lifts_of, place_of
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED

SECOND = timedelta(seconds=1)


def refused_as(answer, why):
    return answer.taken is Taken.REFUSED and answer.reason == (
        f"{Refusal.CANT_LIFT.value}: {why.value}"
    )


def test_the_lift_is_written_at_the_holds_stage_and_round_by_the_warden(flow, lift):
    assert lift() == STORED
    [hold] = flow.of(Held)
    [lifted] = lifts_of(flow)
    assert (lifted.work, lifted.stage, lifted.round, lifted.by) == (
        flow.work,
        hold.stage,
        hold.round,
        WHO_CLOSED,
    )
    assert place_of(flow).lifted == lifted


def test_work_that_isnt_held_is_refused(token):
    watching = Watching()
    flow = watching.run_to(Stage.VERIFY)
    kept = list(flow.record.kept)
    answer = lift_the_hold(
        flow.record,
        KnowsOneToken(token),
        LiftArrival(work=flow.work, token=token, at=flow.now, round=1),
    )
    assert refused_as(answer, CantLift.NOT_HELD)
    assert flow.record.kept == kept


def test_work_held_but_not_rolled_back_is_refused(token):
    """A failed health read on an app that was already failing writes no revert, so no `Held`."""
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    watching.healths = [FAILED]
    flow = watching.run_to_watch_and_report()
    for _ in range(3):
        flow.step()
        flow.step()
    with pytest.raises(StageRaisedError):
        flow.step()
    kept = list(flow.record.kept)
    answer = lift_the_hold(
        flow.record,
        KnowsOneToken(token),
        LiftArrival(work=flow.work, token=token, at=flow.now, round=1),
    )
    assert refused_as(answer, CantLift.NOT_HELD)
    assert flow.record.kept == kept


def test_a_hold_already_lifted_is_refused(flow, lift):
    lift()
    kept = list(flow.record.kept)
    assert refused_as(lift(), CantLift.LIFTED)
    assert flow.record.kept == kept


def test_held_work_the_warden_closed_is_refused_as_not_built_yet(held, flow, lift, checker, token):
    past = held.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND
    closed = close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, past), limits=flow.limits
    )
    assert closed == STORED
    kept = list(flow.record.kept)
    assert refused_as(lift(at=past), CantLift.ENDED)
    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.CHANGE_HELD


def test_held_work_the_client_cancelled_is_refused_as_not_built_yet(flow):
    """The client's cancel comes before Release, so held work that counts one is read by hand."""
    place = place_of(flow)
    cancel = Cancelled(work=flow.work, stage=Stage.VERIFY, round=1, by=flow.client, at=flow.now)
    assert refusal_to_lift(replace(place, cancelled=cancel), 1) is CantLift.ENDED


def test_a_lift_that_lost_the_race_to_a_close_is_kept_with_no_effect_and_refused(
    held, flow, lift, checker, token
):
    past = held.arrival() + flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND

    def close_first():
        close_the_work(
            flow.record, checker, CloseArrival(flow.work, token, past), limits=flow.limits
        )

    answer = lift(record=Spy(flow.record, before_add=close_first), at=past)
    assert refused_as(answer, CantLift.ENDED)
    assert len(lifts_of(flow)) == 1
    assert flow.step().kind is StepKind.CHANGE_HELD


def test_a_lift_is_only_at_watch_and_report(flow):
    for stage in Stage:
        if stage is Stage.WATCH_AND_REPORT:
            continue
        with pytest.raises(ValueError, match="^the Warden lifts a hold only at Watch and report$"):
            Lifted(work=flow.work, stage=stage, round=1, by=WHO_CLOSED, at=flow.now)


def test_another_act_arriving_is_refused(flow, checker, token):
    answer = lift_the_hold(
        flow.record, checker, CloseArrival(work=flow.work, token=token, at=flow.now)
    )
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert lifts_of(flow) == []


def test_a_lift_that_names_another_round_is_refused(flow, lift):
    kept = list(flow.record.kept)
    assert refused_as(lift(round=2), CantLift.ANOTHER_ROUND)
    assert flow.record.kept == kept


@pytest.mark.parametrize("round", [None, 0, -1, "1", 1.0, True])
def test_a_round_that_isnt_a_whole_number_from_1_is_refused_and_adds_nothing(flow, lift, round):
    kept = list(flow.record.kept)
    answer = lift(round=round)
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert answer.reason == f"{Refusal.NOT_A_REQUEST.value}: its round is wrong or blank"
    assert flow.record.kept == kept


def test_the_token_is_checked_before_the_round(flow, token):
    other = KnowsOneToken(SecretValue(f"made-up-{secrets.token_hex(16)}"))
    arrived = LiftArrival(work=flow.work, token=token, at=flow.now, round=0)
    assert lift_the_hold(flow.record, other, arrived).refusal is Refusal.LOGIN_REFUSED
