"""The contract of the fact that says why Make ends the work (D-165): only Make says it, only on a
"nothing was needed" line, once, and only with the value the contract holds."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import KIND_FACTS, WHY_MAKE_ENDS_THE_WORK, WhyMakeEndsTheWork
from sds.orchestrator.stage_contract import Given, Returned, contract_problems
from sds.orchestrator.stages import Stage

ALREADY_THERE = WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION
SAID = WHY_MAKE_ENDS_THE_WORK.said(ALREADY_THERE)


def problems(stage, outcome, *facts):
    given = Given("work-1", stage, 1, ())
    return contract_problems(given, Returned(outcome, "a line", facts=facts))


def test_the_facts_name_and_value_are_the_models_words():
    assert SAID == ("why Make ends the work", "the dependency was already at the approved version")
    assert list(WhyMakeEndsTheWork) == [
        ALREADY_THERE,
        WhyMakeEndsTheWork.CHANGE_REQUESTS_ARE_REFUSED,
    ]
    assert WHY_MAKE_ENDS_THE_WORK in KIND_FACTS


def test_make_may_say_it_on_a_nothing_was_needed_line():
    assert problems(Stage.MAKE, Outcome.NOTHING_NEEDED, SAID) == ()


def test_the_fact_is_read_back_by_its_own_contract():
    assert WHY_MAKE_ENDS_THE_WORK.read((SAID,)) is ALREADY_THERE


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.FAILED])
def test_make_saying_it_on_another_outcome_is_refused(outcome):
    assert problems(Stage.MAKE, outcome, SAID) == (
        "why Make ends the work is said only when Make needed nothing",
    )


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.MAKE])
def test_another_stage_saying_it_is_refused(stage):
    assert problems(stage, Outcome.NOTHING_NEEDED, SAID) == (
        f"{stage.value} can't say why Make ends the work; only Make does",
    )


def test_saying_it_twice_is_refused():
    assert problems(Stage.MAKE, Outcome.NOTHING_NEEDED, SAID, SAID) == (
        "it said why Make ends the work more than once",
    )


def test_a_value_the_contract_lacks_is_refused():
    said = ("why Make ends the work", "it felt like it")
    assert problems(Stage.MAKE, Outcome.NOTHING_NEEDED, said) == (
        "why Make ends the work can't be 'it felt like it'",
    )
