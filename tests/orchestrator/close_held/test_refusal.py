"""Who may close held work (rule 36, HQ decision D-156): the Warden may close held work that isn't
lifted, inside Watch and report's limit as past it, since it came to the Warden. Lifted work isn't
held any more, so inside the limit it's refused as not come to the Warden. The refusals that come
before it keep their order: closed, cancelled, stopped before Make, and finished come first."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.closing import CantClose, refusal_to_close
from sds.orchestrator.entries import (
    Cancelled,
    Closed,
    Held,
    Lifted,
    Outcome,
    StageLine,
    Stopped,
)
from sds.orchestrator.kind_of_work import Approval
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, Stage
from tests.orchestrator.cancel.conftest import KnowsOneToken as ClientsChecker
from tests.orchestrator.lift.conftest import place_of

WORK = "work-1"
AT = datetime(2026, 12, 12, 12, tzinfo=UTC)
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
HERE = {"work": WORK, "stage": Stage.WATCH_AND_REPORT, "round": 1, "at": AT}
HELD = Held(**HERE, by=INSTANCE, commit="3" * 40)


def held_place(**changes):
    """Held work at Watch and report, inside its limit, unless `changes` say otherwise."""
    place = Place(work=WORK, stage=Stage.WATCH_AND_REPORT, round=1, arrived_at=AT, held=HELD)
    return replace(place, **changes)


def test_held_unlifted_work_inside_the_limit_may_be_closed():
    assert refusal_to_close(held_place(), None) is None


def test_held_and_lifted_work_inside_the_limit_is_refused_as_not_come_to_the_warden():
    place = held_place(lifted=Lifted(**HERE, by=WARDEN))
    assert refusal_to_close(place, None) is CantClose.DIDNT_COME_TO_THE_WARDEN


@pytest.mark.parametrize(
    ("changes", "refusal"),
    [
        ({"closed": Closed(**HERE, by=WARDEN)}, CantClose.CLOSED),
        ({"cancelled": Cancelled(**HERE, by=CLIENT)}, CantClose.CANCELLED),
        (
            {
                "stopped": Stopped(
                    work=WORK, stage=Stage.DECIDE, round=1, by=INSTANCE, at=AT, reason="a stop"
                )
            },
            CantClose.STOPPED,
        ),
        (
            {
                "stage": LAST,
                "line": StageLine(**HERE, by=INSTANCE, outcome=Outcome.DONE, line="done"),
            },
            CantClose.FINISHED,
        ),
    ],
    ids=["closed", "cancelled", "stopped before Make", "finished"],
)
def test_held_work_keeps_the_refusals_that_come_before_the_held_case(changes, refusal):
    assert refusal_to_close(held_place(**changes), None) is refusal


def test_held_work_the_warden_closed_is_refused_as_closed(closed_held, flow):
    assert refusal_to_close(place_of(flow), None) is CantClose.CLOSED


def test_held_work_the_client_cancelled_is_refused_as_cancelled(held, flow, token, close):
    arrived = CancelArrival(work=flow.work, token=token, at=flow.now)
    assert cancel_my_work(flow.record, ClientsChecker(token), arrived) == STORED
    assert refusal_to_close(place_of(flow), None) is CantClose.CANCELLED
    assert close().reason == f"{Refusal.CANT_CLOSE.value}: {CantClose.CANCELLED.value}"
    assert flow.of(Closed) == []


@pytest.mark.parametrize("approved_by", [Approval.A_HOUSE_RULE])
def test_held_work_a_house_rule_approved_may_be_closed(flow, close):
    assert close() == STORED
    [closed] = flow.of(Closed)
    assert (closed.stage, closed.round) == (Stage.WATCH_AND_REPORT, 1)


def test_held_and_lifted_work_before_the_move_to_make_is_refused(held, flow, lift, close):
    assert lift() == STORED
    answer = close()
    assert (
        answer.reason == f"{Refusal.CANT_CLOSE.value}: {CantClose.DIDNT_COME_TO_THE_WARDEN.value}"
    )
    assert flow.of(Closed) == []
