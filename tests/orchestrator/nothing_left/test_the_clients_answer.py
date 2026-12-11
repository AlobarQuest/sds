"""The client's answer in a rebuilt round in which Make and Verify each needed nothing, through the
add-an-acceptance path, which this piece doesn't change. Before the end is written, Verify's line
doesn't say whether the change is the same, so the answer is refused by that name; after it, the
work is finished. Work something happened to start never takes the client's answer. Either way
nothing is added, and the end is the same."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance, AcceptanceArrival, add_an_acceptance
from sds.watch_and_report.stage import NOTHING_LINE
from tests.decide.conftest import KnowsOneToken
from tests.orchestrator.nothing_left.conftest import DOORS, ended, later_lines, nothing_left_in
from tests.orchestrator.same_change.conftest import STEPS_TO_THE_LINE, verify_line_in

BEFORE = {
    Door.SOMEONE_ASKED: CantAccept.REBUILT_CHANGE_UNSAID,
    Door.SOMETHING_HAPPENED: CantAccept.NOT_ASKED_FOR,
}
AFTER = {
    Door.SOMEONE_ASKED: CantAccept.FINISHED,
    Door.SOMETHING_HAPPENED: CantAccept.NOT_ASKED_FOR,
}


def answer(flow, given):
    token = SecretValue(f"made-up-{secrets.token_hex(16)}")
    arrived = AcceptanceArrival(work=flow.work, round=2, answer=given, token=token, at=flow.now)
    return add_an_acceptance(flow.record, KnowsOneToken(token), arrived)


def to_verifys_line(flow, door):
    """The work stands at Verify in round 2 with its "nothing was needed" line, which nothing has
    read yet."""
    nothing_left_in(flow, door)
    flow.run_to(Stage.MAKE)
    for _ in range(STEPS_TO_THE_LINE * 2):
        if verify_line_in(flow, 2) is not None:
            return flow
        if flow.step().kind is StepKind.WAITING:
            flow.accept()
    raise AssertionError("Verify never had its line in round 2")


def refused(found, why):
    assert (found.taken, found.refusal) == (Taken.REFUSED, Refusal.CANT_ACCEPT)
    assert found.reason == f"{Refusal.CANT_ACCEPT.value}: {why.value}"


@pytest.mark.parametrize("given", list(Acceptance), ids=lambda one: one.name)
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_an_answer_before_the_end_is_written_is_refused_and_the_work_still_ends(flow, door, given):
    to_verifys_line(flow, door)
    kept = len(flow.record.kept)
    refused(answer(flow, given), BEFORE[door])
    assert len(flow.record.kept) == kept
    assert flow.run().kind is StepKind.FINISHED
    assert [line for *_, line in later_lines(flow, 2)] == [ended(2), NOTHING_LINE]


@pytest.mark.parametrize("given", list(Acceptance), ids=lambda one: one.name)
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_an_answer_after_the_end_is_written_is_refused(flow, door, given):
    to_verifys_line(flow, door)
    assert flow.run().kind is StepKind.FINISHED
    kept = len(flow.record.kept)
    refused(answer(flow, given), AFTER[door])
    assert len(flow.record.kept) == kept
