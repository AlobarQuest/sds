"""Decide's stage on the conveyor: the call it makes, the answer it reads, the line it writes for a
refusal, and the errors it raises by name in place of an outcome."""

import pytest

from sds.decide.stage import APPROVAL_CALL, CouldntCheckError, DecideStage
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Called, Outcome, Proposed, StageLine
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Returned, given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from tests.orchestrator.conftest import ScriptedStage


def decide_lines(flow):
    return [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]


def decide_calls(flow):
    return [entry for entry in flow.of(Called) if entry.stage is Stage.DECIDE]


def test_with_no_answer_the_stage_calls_the_client_once(flow, deciding):
    deciding.to_decide()
    assert flow.step().kind is StepKind.RAN
    [called] = decide_calls(flow)
    assert called.call == PersonCall(
        name=APPROVAL_CALL, ask=called.call.ask, of=ActorKind.PERSON_AT_THE_CLIENT
    )
    assert "proposal version 1" in called.call.ask
    assert flow.step().kind is StepKind.WAITING
    assert [placed.call for placed in flow.person.placed] == [called.call]


def test_the_clients_answer_ends_the_call_and_the_next_step_writes_the_line(flow, deciding):
    deciding.to_decide()
    flow.step()
    flow.step()
    deciding.answer()
    assert flow.step().kind is StepKind.RAN
    [line] = decide_lines(flow)
    assert line.outcome is Outcome.DONE
    assert len(flow.person.placed) == 1
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.MAKE, 1)


def test_an_answer_kept_before_the_stage_first_runs_makes_no_call(flow, deciding):
    deciding.to_decide()
    deciding.answer()
    assert flow.step().kind is StepKind.RAN
    assert decide_calls(flow) == []
    assert flow.person.placed == []
    [line] = decide_lines(flow)
    assert line.outcome is Outcome.DONE


@pytest.mark.parametrize("called_first", [True, False])
def test_a_refusal_is_a_nothing_was_needed_line_that_names_the_fingerprint(
    flow, deciding, called_first
):
    deciding.to_decide()
    if called_first:
        flow.step()
    deciding.answer(Answer.REFUSE, reason="not this one")
    placed = list(flow.person.placed)
    assert flow.step().kind is StepKind.RAN
    [line] = decide_lines(flow)
    stored = deciding.stored()
    computed = fingerprint(stored.version).sha256
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert line.line == f"the client refused proposal version 1 (sha256:{computed})"
    assert line.facts == ()
    assert "not this one" not in line.line
    assert flow.person.placed == placed
    assert flow.stages[Stage.MAKE].given == []


def test_work_that_something_happened_to_start_with_no_version_is_couldnt_check(flow, deciding):
    """The real Propose writes such work no version, so its entries before Decide are built by a
    scripted Intake and Propose, and no version is stored."""
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "it came in", facts=(DOOR.said(Door.SOMETHING_HAPPENED),)
    )
    flow.stages[Stage.PROPOSE] = ScriptedStage(Stage.PROPOSE)
    flow.record.kept = []
    deciding.to_decide()
    error = deciding.raised()
    assert isinstance(error, CouldntCheckError)
    assert "proposal version" in str(error)
    assert decide_lines(flow) == [] and decide_calls(flow) == []


def test_a_door_that_cant_be_read_is_couldnt_check(flow, deciding):
    flow.stages[Stage.INTAKE].default_facts = False
    deciding.to_decide()
    error = deciding.raised()
    assert isinstance(error, CouldntCheckError)
    assert DOOR.name in str(error)
    assert decide_lines(flow) == [] and decide_calls(flow) == []


def test_a_stored_version_that_cant_be_read_is_couldnt_check(flow, deciding):
    flow.stages[Stage.PROPOSE] = ScriptedStage(Stage.PROPOSE)
    deciding.to_decide()
    assert flow.of(Proposed) == []
    error = deciding.raised()
    assert isinstance(error, CouldntCheckError)
    assert "proposal version" in str(error)
    assert decide_lines(flow) == [] and decide_calls(flow) == []


def test_an_answer_to_a_version_that_isnt_stored_is_couldnt_check(flow, deciding):
    """It ends the call, as any answer in the round does, and the stage can't read it."""
    deciding.to_decide()
    flow.step()
    flow.record.add(deciding.answered(number=2))
    error = deciding.raised()
    assert isinstance(error, CouldntCheckError)
    assert "answer" in str(error)
    assert decide_lines(flow) == []


def test_an_answer_the_record_kept_with_no_effect_is_couldnt_check(flow, deciding):
    """An answer added before the work came to Decide has no standing."""
    flow.run_to(Stage.PROPOSE)
    flow.step()
    flow.step()
    flow.step()
    flow.record.add(deciding.answered())
    flow.run_to(Stage.DECIDE)
    error = deciding.raised()
    assert isinstance(error, CouldntCheckError)
    assert "answer" in str(error)
    assert decide_lines(flow) == []


def test_the_stage_is_decide_and_gives_back_the_same_for_the_same_given(flow, deciding):
    deciding.to_decide()
    deciding.answer()
    entries = flow.record.entries(flow.work)
    place = where_it_stands(flow.work, entries)
    assert place is not None
    given = given_to_a_stage(place, entries)
    stage = DecideStage()
    assert stage.stage is Stage.DECIDE
    assert stage.run(given) == stage.run(given)
