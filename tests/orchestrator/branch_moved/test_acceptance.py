"""In a round rebuilt because the default branch moved, work someone asked for is refused by name:
whether the rebuilt change is the same as the one the client accepted isn't built, so the client
isn't asked, and an acceptance isn't taken. Work something happened to start is accepted by SDS's
check, as in any round."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.accepting import CantAccept, refusal_to_accept
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, Outcome, Stopped
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.next_move import MoveTo, UnstatedCaseError, Wait, next_move
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance
from tests.decide.conftest import KnowsOneToken
from tests.orchestrator.branch_moved.conftest import (
    line,
    place_at,
    release_fails_once_with_the_fact,
)

REBUILT = CantAccept.A_REBUILT_ROUND


def verified(flow, round=2, rebuilt_rounds=(2,), **changes):
    done = line(flow, Stage.VERIFY, round, Outcome.DONE, ())
    return place_at(flow, Stage.VERIFY, round, line=done, rebuilt_rounds=rebuilt_rounds, **changes)


def test_asked_for_work_in_a_rebuilt_round_is_refused_by_name(flow):
    assert refusal_to_accept(verified(flow)) is REBUILT


def test_the_refusal_comes_before_the_round_is_compared(flow):
    assert refusal_to_accept(verified(flow), round=1) is REBUILT


def test_ended_work_keeps_its_own_name(flow):
    stopped = Stopped(
        work=flow.work, stage=Stage.VERIFY, round=2, by=flow.instance, at=flow.now, reason="a stop"
    )
    assert refusal_to_accept(verified(flow, stopped=stopped)) is CantAccept.STOPPED


def test_a_rebuilt_round_with_no_verify_line_does_not_wait(flow):
    place = place_at(flow, Stage.VERIFY, round=2, rebuilt_rounds=(2,))
    assert refusal_to_accept(place) is CantAccept.NOT_WAITING


def test_next_move_refuses_it_by_name(flow):
    with pytest.raises(UnstatedCaseError, match=f"^Verify has its line, and {REBUILT.value}$"):
        next_move(verified(flow), Outcome.DONE, flow.budget)


def test_a_round_after_a_rebuilt_one_waits_as_any_round(flow):
    place = verified(flow, round=3, rebuilt_rounds=(2,))
    assert next_move(place, Outcome.DONE, flow.budget) == Wait(
        "Release waits for the client's acceptance"
    )


def test_something_happened_work_in_a_rebuilt_round_is_accepted_by_check(flow):
    place = verified(flow, door=Door.SOMETHING_HAPPENED, approved_by=Approval.A_HOUSE_RULE)
    assert next_move(place, Outcome.DONE, flow.budget) == MoveTo(
        Stage.RELEASE, 2, accepted_by_check=True
    )


def test_on_the_conveyor_the_step_is_refused_with_an_alert_and_adds_nothing_again(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    step = flow.run()
    assert step.kind is StepKind.REFUSED
    assert step.alert
    assert REBUILT.value in step.reason
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    kept = list(flow.record.kept)
    assert flow.step() == step
    assert flow.record.kept == kept


def test_the_add_an_acceptance_path_refuses_the_clients_answer(flow):
    release_fails_once_with_the_fact(flow)
    flow.run_to(Stage.RELEASE)
    flow.run()
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrived = AcceptanceArrival(
        work=flow.work, round=2, answer=Acceptance.ACCEPT, token=token, at=flow.now
    )
    found = add_an_acceptance(flow.record, KnowsOneToken(token), arrived)
    assert found.taken is Taken.REFUSED
    assert found.refusal is Refusal.CANT_ACCEPT
    assert REBUILT.value in found.reason
    assert [entry.round for entry in flow.of(Accepted)] == [1]
