"""Rule 7, the client's cancel from the hold (HQ decision D-156): the cancel adds one `Cancelled`,
by the person at the client, and no approval, answer, or directive, and the Warden can't cancel
through the client's path."""

from sds.intake.answers import Taken
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.cancel_my_work import CancelArrival, cancel_my_work
from sds.orchestrator.entries import Cancelled


def test_rule_7_the_cancel_of_held_work_adds_only_the_clients_cancelled(held, flow, cancel):
    before = list(flow.record.kept)
    cancel()
    after = flow.record.kept
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Cancelled
    assert added.by.kind is ActorKind.PERSON_AT_THE_CLIENT


def test_rule_7_the_warden_cant_cancel_held_work_through_the_clients_path(
    held, flow, checker, token
):
    before = list(flow.record.kept)
    arrived = CancelArrival(work=flow.work, token=token, at=flow.now)
    answer = cancel_my_work(flow.record, checker, arrived)
    assert answer.taken is Taken.COULDNT_CHECK
    assert flow.record.kept == before
