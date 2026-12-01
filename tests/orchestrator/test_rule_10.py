"""Rule 10: two acceptances for work the client asked for, also when a directive covers it.

For all other work, SDS's own check at Verify is the acceptance, and the record names it as a
machine's (rule 31). Other work is what came in because something happened: a directive, a house
rule, or the client approved it at Decide.
"""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.next_move import MoveTo, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

COVERING = [Approval.A_DIRECTIVE, Approval.A_HOUSE_RULE]
NOT_YET = PersonCall(name="check by hand", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)


def says(flow, stage, *facts):
    flow.stages[stage].script = lambda given: Returned(
        Outcome.DONE, f"{stage.value} was done", facts=facts
    )


def kind(flow, door, approval):
    says(flow, Stage.INTAKE, DOOR.said(door))
    says(flow, Stage.DECIDE, APPROVED_BY.said(approval))


def happened(flow, approval=Approval.A_DIRECTIVE):
    kind(flow, Door.SOMETHING_HAPPENED, approval)


def asked_for(flow):
    kind(flow, Door.SOMEONE_ASKED, Approval.THE_CLIENT)


def at_release(flow):
    return [round for stage, round in flow.visits() if stage is Stage.RELEASE]


def verify_waits_on_a_call(flow):
    """Verify has no line: it called a person, who hasn't replied."""
    flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.CALL, "a station is called", call=NOT_YET
    )
    flow.person.script = lambda placed: None


def machines_acceptance(flow, round=1):
    return AcceptedByCheck(
        work=flow.work, stage=Stage.RELEASE, round=round, by=flow.instance, at=flow.now
    )


# Item 2: work someone asked for, that the client approved.


def test_rule_10_asked_for_work_waits_at_verify_until_the_client_accepts(flow):
    asked_for(flow)
    step = flow.run()
    assert step.kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert at_release(flow) == []

    flow.accept()
    assert flow.run().kind is StepKind.FINISHED
    assert at_release(flow) == [1]
    assert flow.of(AcceptedByCheck) == []


@pytest.mark.parametrize("approval", Approval)
def test_rule_10_a_machines_acceptance_never_opens_release_for_asked_for_work(flow, approval):
    kind(flow, Door.SOMEONE_ASKED, approval)
    flow.run()
    flow.record.add(machines_acceptance(flow))
    assert flow.run().kind is StepKind.WAITING
    assert at_release(flow) == []


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
def test_rule_10_asked_for_work_never_gets_the_machines_acceptance(flow, outcome):
    asked_for(flow)
    flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
    flow.stages[Stage.VERIFY].always(outcome)
    assert flow.run().kind is StepKind.WAITING
    assert flow.of(AcceptedByCheck) == []


# Item 3: work that something happened to start, whatever approved it.


@pytest.mark.parametrize("approval", Approval)
def test_rule_10_other_work_is_accepted_by_sds_check_at_verify(flow, approval):
    happened(flow, approval)
    assert flow.run().kind is StepKind.FINISHED
    assert at_release(flow) == [1]
    (accepted,) = flow.of(AcceptedByCheck)
    assert (accepted.stage, accepted.round, accepted.by) == (Stage.RELEASE, 1, flow.instance)
    assert flow.of(Accepted) == []


def test_rule_10_the_machines_acceptance_is_in_the_record_before_release(flow):
    happened(flow)
    flow.run_to(Stage.RELEASE)
    kinds = [type(entry) for entry in flow.record.kept]
    assert kinds[-2:] == [AcceptedByCheck, Moved]


def test_rule_10_a_retry_after_the_machines_acceptance_was_added_adds_nothing(flow):
    """A step that stopped after adding the acceptance, before the move, is safe to run again."""
    happened(flow)
    flow.run_to(Stage.VERIFY)
    flow.step()
    flow.record.add(machines_acceptance(flow))
    flow.now = flow.now.replace(hour=1)
    flow.step()
    assert flow.visits()[-1] == (Stage.RELEASE, 1)
    assert len(flow.of(AcceptedByCheck)) == 1


def test_rule_10_other_work_that_needed_nothing_made_is_accepted_by_the_check(flow):
    happened(flow)
    flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
    flow.stages[Stage.VERIFY].always(Outcome.NOTHING_NEEDED)
    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.of(AcceptedByCheck)) == 1


@pytest.mark.parametrize("actor", ["client", "warden", "module_actor", "model_actor"])
def test_rule_10_the_machines_acceptance_is_never_recorded_as_anyone_elses(flow, actor):
    with pytest.raises(ValueError, match="can't be by"):
        AcceptedByCheck(
            work=flow.work, stage=Stage.RELEASE, round=1, by=getattr(flow, actor), at=flow.now
        )


def test_rule_10_the_machines_acceptance_is_release_s_entry(flow):
    with pytest.raises(ValueError, match="its stage is Release"):
        AcceptedByCheck(work=flow.work, stage=Stage.VERIFY, round=1, by=flow.instance, at=flow.now)


def at_verify(flow, door, approval, accepted):
    return Place(
        work=flow.work,
        stage=Stage.VERIFY,
        round=1,
        arrived_at=flow.start,
        decided=Outcome.DONE,
        made=Outcome.DONE,
        door=door,
        approved_by=approval,
        accepted=accepted,
    )


@pytest.mark.parametrize("accepted", [True, False])
@pytest.mark.parametrize("approval", Approval)
def test_rule_10_other_work_moves_on_the_check_whether_or_not_a_person_accepted(
    flow, approval, accepted
):
    place = at_verify(flow, Door.SOMETHING_HAPPENED, approval, accepted)
    then = next_move(place, Outcome.DONE, flow.budget)
    assert then == MoveTo(Stage.RELEASE, 1, accepted_by_check=True)


@pytest.mark.parametrize("approval", Approval)
def test_rule_10_asked_for_work_moves_only_on_a_persons_acceptance(flow, approval):
    place = at_verify(flow, Door.SOMEONE_ASKED, approval, accepted=False)
    assert isinstance(next_move(place, Outcome.DONE, flow.budget), Wait)
    accepted = at_verify(flow, Door.SOMEONE_ASKED, approval, accepted=True)
    assert next_move(accepted, Outcome.DONE, flow.budget) == MoveTo(Stage.RELEASE, 1)


def test_rule_10_a_persons_acceptance_never_opens_release_for_other_work(flow):
    happened(flow)
    verify_waits_on_a_call(flow)
    flow.run_to(Stage.VERIFY)
    flow.accept(round=1)
    assert flow.run().kind is StepKind.WAITING
    assert at_release(flow) == []


def test_rule_10_other_work_moves_by_the_check_even_when_a_person_accepted(flow):
    happened(flow)
    flow.run_to(Stage.VERIFY)
    flow.accept(round=1)
    assert flow.run().kind is StepKind.FINISHED
    assert len(flow.of(AcceptedByCheck)) == 1


# Item 4: what is never an acceptance.


def test_rule_10_a_failed_check_is_never_the_machines_acceptance(flow):
    happened(flow)
    flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    assert flow.run().kind is StepKind.STOPPED
    assert flow.of(AcceptedByCheck) == []
    assert at_release(flow) == []


def test_rule_10_a_missing_verify_line_is_never_the_machines_acceptance(flow):
    happened(flow)
    verify_waits_on_a_call(flow)
    assert flow.run().kind is StepKind.WAITING
    assert flow.of(AcceptedByCheck) == []
    assert at_release(flow) == []


@pytest.mark.parametrize("door", Door)
@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.DECIDE])
def test_rule_10_work_whose_kind_is_not_said_is_refused_at_verify(flow, stage, door):
    kind(flow, door, Approval.A_DIRECTIVE)
    flow.stages[stage].default_facts = False
    says(flow, stage)
    step = flow.run_accepted()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert "couldn't be read" in step.reason
    assert flow.of(AcceptedByCheck) == []
    assert at_release(flow) == []


def test_rule_10_the_default_facts_can_be_switched_off(flow):
    flow.stages[Stage.INTAKE].default_facts = False
    flow.run_to(Stage.PROPOSE)
    (intake,) = [line for line in flow.of(StageLine) if line.stage is Stage.INTAKE]
    assert intake.facts == ()


def test_rule_10_a_fact_the_record_holds_that_cannot_be_read_is_refused_at_verify(flow):
    """A line in the record with a value the contract doesn't know, however it got there."""
    happened(flow)
    flow.step()
    flow.record.add(
        StageLine(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=flow.instance,
            at=flow.now,
            outcome=Outcome.DONE,
            line="Intake was done",
            facts=((DOOR.name, "a door nobody named"),),
        )
    )
    step = flow.run_accepted()
    assert step.kind is StepKind.REFUSED
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert flow.of(AcceptedByCheck) == []


@pytest.mark.parametrize(
    ("stage", "fact"),
    [
        (Stage.INTAKE, (DOOR.name, "a door nobody named")),
        (Stage.DECIDE, (APPROVED_BY.name, "the Warden")),
        (Stage.INTAKE, APPROVED_BY.said(Approval.THE_CLIENT)),
        (Stage.PROPOSE, DOOR.said(Door.SOMEONE_ASKED)),
    ],
)
def test_rule_10_a_kind_fact_that_is_wrong_for_the_contract_is_refused_where_it_is_said(
    flow, stage, fact
):
    says(flow, stage, fact)
    step = flow.run_accepted()
    assert (step.kind, step.alert) == (StepKind.REFUSED, True)
    assert flow.visits()[-1][0] is stage
    assert fact[0] in step.reason


def test_rule_10_a_kind_fact_said_twice_is_refused(flow):
    says(flow, Stage.INTAKE, DOOR.said(Door.SOMEONE_ASKED), DOOR.said(Door.SOMETHING_HAPPENED))
    assert flow.run().kind is StepKind.REFUSED
    assert flow.visits()[-1][0] is Stage.INTAKE


def test_rule_10_what_approved_the_work_is_said_only_when_decide_is_done(flow):
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.NOTHING_NEEDED, "nothing", facts=(APPROVED_BY.said(Approval.THE_CLIENT),)
    )
    assert flow.run().kind is StepKind.REFUSED
    assert flow.visits()[-1][0] is Stage.DECIDE


# Work someone asked for, that a directive or a house rule also covers.


@pytest.mark.parametrize("approval", COVERING)
def test_rule_10_asked_for_work_a_directive_or_house_rule_covers_waits_for_the_client(
    flow, approval
):
    kind(flow, Door.SOMEONE_ASKED, approval)
    step = flow.run()
    assert step.kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert at_release(flow) == []

    flow.accept()
    assert flow.run().kind is StepKind.FINISHED
    assert at_release(flow) == [1]
    assert flow.of(AcceptedByCheck) == []


@pytest.mark.parametrize("approval", COVERING)
def test_rule_10_asked_for_work_a_directive_or_house_rule_covers_is_not_accepted_by_check(
    flow, approval
):
    place = at_verify(flow, Door.SOMEONE_ASKED, approval, accepted=True)
    then = next_move(place, Outcome.DONE, flow.budget)
    assert then == MoveTo(Stage.RELEASE, 1)


# Work Decide needed nothing for changes nothing, and needs no acceptance.


@pytest.mark.parametrize("door", Door)
def test_rule_10_work_that_decide_needed_nothing_for_finishes_with_no_acceptance(flow, door):
    says(flow, Stage.INTAKE, DOOR.said(door))
    flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    assert flow.run().kind is StepKind.FINISHED
    assert at_release(flow) == []
    assert flow.of(AcceptedByCheck) == []
    assert flow.of(Accepted) == []


# Work something happened to start, that the client approved at Decide (D-103).


def test_rule_10_something_happened_and_the_client_approved_opens_release_on_sds_check(flow):
    kind(flow, Door.SOMETHING_HAPPENED, Approval.THE_CLIENT)
    assert flow.run().kind is StepKind.FINISHED
    assert at_release(flow) == [1]
    assert flow.of(Accepted) == []


def test_rule_10_something_happened_and_the_client_approved_names_the_machines_acceptance(flow):
    kind(flow, Door.SOMETHING_HAPPENED, Approval.THE_CLIENT)
    flow.run_to(Stage.RELEASE)
    (accepted,) = flow.of(AcceptedByCheck)
    assert (accepted.stage, accepted.round, accepted.by) == (Stage.RELEASE, 1, flow.instance)


def test_rule_10_something_happened_and_the_client_approved_never_waits_for_a_person(flow):
    place = at_verify(flow, Door.SOMETHING_HAPPENED, Approval.THE_CLIENT, accepted=False)
    then = next_move(place, Outcome.DONE, flow.budget)
    assert then == MoveTo(Stage.RELEASE, 1, accepted_by_check=True)


# Item 5: what the model doesn't state is refused by name.


def test_rule_10_other_work_whose_candidate_verify_did_not_check_is_refused(flow):
    happened(flow)
    flow.stages[Stage.VERIFY].always(Outcome.NOTHING_NEEDED)
    step = flow.run()
    assert step.kind is StepKind.REFUSED
    assert "Verify checked nothing" in step.reason
    assert flow.of(AcceptedByCheck) == []


@pytest.mark.parametrize(
    ("door", "approval", "unread"),
    [
        (None, Approval.THE_CLIENT, DOOR.name),
        (Door.SOMETHING_HAPPENED, None, APPROVED_BY.name),
        (Door.SOMEONE_ASKED, None, APPROVED_BY.name),
    ],
)
def test_rule_10_the_unstated_cases_are_refused_by_name_where_the_move_is_worked_out(
    flow, door, approval, unread
):
    place = at_verify(flow, door, approval, accepted=True)
    with pytest.raises(UnstatedCaseError, match=f"{unread} couldn't be read"):
        next_move(place, Outcome.DONE, flow.budget)
