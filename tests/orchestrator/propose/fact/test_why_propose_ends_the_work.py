"""The contract of the fact that says why Propose ends the work (D-137): only Propose says it, only
on a "nothing was needed" line, once, and only with the value the contract holds."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import (
    KIND_FACTS,
    WHY_PROPOSE_ENDS_THE_WORK,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.stage_contract import Given, Returned, contract_problems
from sds.orchestrator.stages import Stage

STOPS_IT = WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT
SAID = WHY_PROPOSE_ENDS_THE_WORK.said(STOPS_IT)


def problems(stage, outcome, *facts):
    given = Given("work-1", stage, 1, ())
    return contract_problems(given, Returned(outcome, "a line", facts=facts))


def test_the_facts_name_and_value_are_the_models_words():
    assert SAID == ("why Propose ends the work", "the client's version limit stops it")
    assert [member.value for member in WhyProposeEndsTheWork] == [
        "the client's version limit stops it",
        "the update is held",
        "SDS doesn't take change requests yet",
    ]
    assert WHY_PROPOSE_ENDS_THE_WORK in KIND_FACTS


def test_propose_may_say_it_on_a_nothing_was_needed_line():
    assert problems(Stage.PROPOSE, Outcome.NOTHING_NEEDED, SAID) == ()


def test_the_fact_is_read_back_by_its_own_contract():
    assert WHY_PROPOSE_ENDS_THE_WORK.read((SAID,)) is STOPS_IT


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.FAILED])
def test_propose_saying_it_on_another_outcome_is_refused(outcome):
    assert problems(Stage.PROPOSE, outcome, SAID) == (
        "why Propose ends the work is said only when Propose needed nothing",
    )


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.PROPOSE])
def test_another_stage_saying_it_is_refused(stage):
    assert problems(stage, Outcome.NOTHING_NEEDED, SAID) == (
        f"{stage.value} can't say why Propose ends the work; only Propose does",
    )


def test_saying_it_twice_is_refused():
    assert problems(Stage.PROPOSE, Outcome.NOTHING_NEEDED, SAID, SAID) == (
        "it said why Propose ends the work more than once",
    )


def test_a_value_the_contract_lacks_is_refused():
    said = ("why Propose ends the work", "it felt like it")
    assert problems(Stage.PROPOSE, Outcome.NOTHING_NEEDED, said) == (
        "why Propose ends the work can't be 'it felt like it'",
    )
