"""Rule 10: work the client asked for needs the client's acceptance before Release. The client's
answer for a round counts once Verify has its line in that round, and the first answer in the
record stands. Work something happened to start is accepted by SDS's check, and the client's not
accepting changes nothing for it (D-132)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, NotAccepted, Outcome, StageLine
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.next_move import AFTER_VERIFY, MoveTo, Wait, next_move
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import LAST, Stage
from tests.orchestrator.not_accepted.conftest import (
    ENDED,
    WATCHED,
    later_lines,
    not_accepted,
    something_happened,
    the_person_replies,
    verify_waits_on_a_call,
)


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def runs(flow):
    """Every step until the work stops moving, so a refusal among them is seen."""
    steps = []
    for _ in range(50):
        steps.append(flow.step())
        if steps[-1].kind not in (StepKind.MOVED, StepKind.RAN, StepKind.REPLIED):
            return steps
    raise AssertionError("the work never stopped moving")


def at_verify(flow, **changed):
    values = {
        "work": flow.work,
        "stage": Stage.VERIFY,
        "round": 3,
        "arrived_at": flow.start,
        "decided": Outcome.DONE,
        "made": Outcome.DONE,
        "door": Door.SOMEONE_ASKED,
        "approved_by": Approval.THE_CLIENT,
    }
    return Place(**(values | changed))


def entry(flow, kind, round=3):
    return kind(work=flow.work, stage=Stage.RELEASE, round=round, by=flow.client, at=flow.now)


# What happens next, from where the work stands.


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
def test_rule_10_not_accepted_work_moves_to_the_last_stage_with_both_accounted_for(flow, outcome):
    here = at_verify(flow, made=outcome, not_accepted=entry(flow, NotAccepted))
    then = next_move(here, outcome, flow.budget)
    assert then == MoveTo(
        LAST, 3, accounts_for=AFTER_VERIFY, because="the client didn't accept round 3"
    )


def test_rule_10_work_with_no_answer_still_waits(flow):
    then = next_move(at_verify(flow), Outcome.DONE, flow.budget)
    assert then == Wait("Release waits for the client's acceptance")


def test_rule_10_accepted_work_still_moves_to_release(flow):
    then = next_move(at_verify(flow, accepted=True), Outcome.DONE, flow.budget)
    assert then == MoveTo(Stage.RELEASE, 3)


@pytest.mark.parametrize("approval", Approval)
def test_rule_10_work_something_happened_to_start_never_reads_it(flow, approval):
    here = at_verify(
        flow,
        door=Door.SOMETHING_HAPPENED,
        approved_by=approval,
        not_accepted=entry(flow, NotAccepted),
    )
    then = next_move(here, Outcome.DONE, flow.budget)
    assert then == MoveTo(Stage.RELEASE, 3, accepted_by_check=True)


# Which answer counts, read from the record.


def test_rule_10_an_answer_after_verify_s_line_is_read(flow):
    flow.run()
    not_accepted(flow)
    place = place_of(flow)
    (kept,) = flow.of(NotAccepted)
    assert place.not_accepted == kept
    assert not place.accepted


def test_rule_10_an_answer_from_an_earlier_round_is_not_read(flow):
    flow.stages[Stage.VERIFY].script = lambda given: (
        Returned(Outcome.FAILED, "Verify failed")
        if given.round == 1
        else Returned(Outcome.DONE, "Verify was done")
    )
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    not_accepted(flow, round=1)
    assert place_of(flow).not_accepted is None
    assert flow.run().kind is StepKind.WAITING
    assert later_lines(flow) == []


def test_rule_10_an_answer_added_before_verify_s_line_in_its_round_is_not_read(flow):
    verify_waits_on_a_call(flow)
    flow.run()
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert [line for line in flow.of(StageLine) if line.stage is Stage.VERIFY] == []
    not_accepted(flow)
    the_person_replies(flow)
    assert flow.run().kind is StepKind.WAITING
    assert [line.stage for line in flow.of(StageLine)][-1] is Stage.VERIFY
    assert place_of(flow).not_accepted is None
    assert later_lines(flow) == []


def test_rule_10_an_accepted_first_stands_and_the_work_moves_to_release(flow):
    flow.run()
    flow.accept()
    not_accepted(flow)
    place = place_of(flow)
    assert place.accepted
    assert place.not_accepted is None
    steps = runs(flow)
    assert StepKind.REFUSED not in [step.kind for step in steps]
    assert steps[-1].kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1) in flow.visits()
    assert ENDED not in [line for *_, line in later_lines(flow)]


def test_rule_10_a_not_accepted_first_stands_and_the_work_ends(flow):
    flow.run()
    not_accepted(flow)
    flow.accept()
    place = place_of(flow)
    assert not place.accepted
    assert place.not_accepted is not None
    steps = runs(flow)
    assert StepKind.REFUSED not in [step.kind for step in steps]
    assert steps[-1].kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1) not in flow.visits()
    assert [line for *_, line in later_lines(flow)] == [ENDED, WATCHED[-1]]


def test_rule_10_an_answer_before_verify_s_line_does_not_stop_a_later_one_counting(flow):
    """The first answer that counts stands: one added before Verify's line never counts."""
    verify_waits_on_a_call(flow)
    flow.run()
    not_accepted(flow)
    the_person_replies(flow)
    assert flow.run().kind is StepKind.WAITING
    flow.accept()
    assert runs(flow)[-1].kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1) in flow.visits()


def test_rule_10_work_something_happened_to_start_moves_to_release_accepted_by_check(flow):
    something_happened(flow)
    verify_waits_on_a_call(flow)
    flow.run()
    the_person_replies(flow)
    for _ in range(10):
        if any(line.stage is Stage.VERIFY for line in flow.of(StageLine)):
            break
        flow.step()
    not_accepted(flow)
    assert place_of(flow).not_accepted is not None
    assert flow.run().kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1) in flow.visits()
    assert len(flow.of(AcceptedByCheck)) == 1
    assert flow.of(Accepted) == []
    assert ENDED not in [line for *_, line in later_lines(flow)]
