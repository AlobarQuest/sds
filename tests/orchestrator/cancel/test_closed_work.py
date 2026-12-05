"""The client's cancel of work the Warden closed is refused as closed, and adds nothing: the first
of a cancel and a close in the record wins."""

from sds.intake.answers import Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.entries import CameToTheWarden, Cancelled, CaseForTheWarden, Closed
from sds.orchestrator.stages import Stage


def test_a_cancel_of_closed_work_is_refused_as_closed(flow, cancel):
    flow.run_to(Stage.PROPOSE)
    flow.record.add(
        CameToTheWarden(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.module_actor,
            at=flow.now,
            case=CaseForTheWarden.TOO_BIG,
        )
    )
    warden = Actor(ActorKind.WARDEN, "the Warden")
    flow.record.add(Closed(work=flow.work, stage=Stage.PROPOSE, round=1, by=warden, at=flow.now))
    answer = cancel()
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_CANCEL
    assert answer.reason == f"{Refusal.CANT_CANCEL.value}: {CantCancel.CLOSED.value}"
    assert flow.of(Cancelled) == []
