"""The contract of the fact that says why the work ends (D-124): only Verify says it, only on a
failed line, once, and only with the value the contract holds."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    DOOR,
    KIND_FACTS,
    WHY_THE_WORK_ENDS,
    WhyTheWorkEnds,
)
from sds.orchestrator.stage_contract import Given, Returned, contract_problems
from sds.orchestrator.stages import Stage

SAID = WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE)


def problems(stage, outcome, *facts):
    given = Given("work-1", stage, 1, ())
    return contract_problems(given, Returned(outcome, "a line", facts=facts))


def test_the_facts_name_and_value_are_the_models_words():
    assert SAID == ("why the work ends", "the proposal is out of date")
    assert [member.value for member in WhyTheWorkEnds] == ["the proposal is out of date"]
    assert WHY_THE_WORK_ENDS in KIND_FACTS


def test_verify_may_say_it_on_a_failed_line():
    assert problems(Stage.VERIFY, Outcome.FAILED, SAID) == ()


def test_the_fact_is_read_back_by_its_own_contract():
    assert WHY_THE_WORK_ENDS.read((SAID,)) is WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
def test_verify_saying_it_on_another_outcome_is_refused(outcome):
    assert problems(Stage.VERIFY, outcome, SAID) == (
        "why the work ends is said only when Verify failed",
    )


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.VERIFY])
def test_another_stage_saying_it_is_refused(stage):
    assert problems(stage, Outcome.FAILED, SAID) == (
        f"{stage.value} can't say why the work ends; only Verify does",
    )


def test_saying_it_twice_is_refused():
    assert problems(Stage.VERIFY, Outcome.FAILED, SAID, SAID) == (
        "it said why the work ends more than once",
    )


def test_a_value_the_contract_lacks_is_refused():
    assert problems(Stage.VERIFY, Outcome.FAILED, ("why the work ends", "it felt like it")) == (
        "why the work ends can't be 'it felt like it'",
    )


def test_the_other_facts_problems_still_name_their_own_outcomes():
    [door, approved_by] = [fact for fact in KIND_FACTS if fact in (DOOR, APPROVED_BY)]
    assert approved_by.problems(Stage.DECIDE, Outcome.FAILED, (("approved by", "the client"),)) == [
        "approved by is said only when Decide is done"
    ]
    assert door.problems(Stage.INTAKE, Outcome.CALL, (("door", "someone asked"),)) == [
        "door is said only when Intake is done, needed nothing, or failed"
    ]
