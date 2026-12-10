"""The contract of the fact that says whether a rebuilt round's change is the same as the accepted
round's (D-136): only Verify says it, only on a done line, once, and only with a value the contract
holds."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import KIND_FACTS, REBUILT_CHANGE, RebuiltChange
from sds.orchestrator.stage_contract import Given, Returned, contract_problems
from sds.orchestrator.stages import Stage

SAID = REBUILT_CHANGE.said(RebuiltChange.THE_SAME)


def problems(stage, outcome, *facts):
    given = Given("work-1", stage, 2, ())
    return contract_problems(given, Returned(outcome, "a line", facts=facts))


def test_the_facts_name_and_values_are_the_models_words():
    assert REBUILT_CHANGE.name == "rebuilt change"
    assert [member.value for member in RebuiltChange] == [
        "the same as the accepted round's",
        "different from the accepted round's",
        "couldn't be compared",
    ]
    assert REBUILT_CHANGE in KIND_FACTS


@pytest.mark.parametrize("value", list(RebuiltChange), ids=lambda value: value.name)
def test_verify_may_say_each_value_on_a_done_line(value):
    said = REBUILT_CHANGE.said(value)
    assert problems(Stage.VERIFY, Outcome.DONE, said) == ()
    assert REBUILT_CHANGE.read((said,)) is value


@pytest.mark.parametrize("outcome", [Outcome.FAILED, Outcome.NOTHING_NEEDED])
def test_verify_saying_it_on_another_outcome_is_refused(outcome):
    assert problems(Stage.VERIFY, outcome, SAID) == (
        "rebuilt change is said only when Verify is done",
    )


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.VERIFY])
def test_another_stage_saying_it_is_refused(stage):
    assert problems(stage, Outcome.DONE, SAID) == (
        f"{stage.value} can't say rebuilt change; only Verify does",
    )


def test_saying_it_twice_is_refused():
    assert problems(Stage.VERIFY, Outcome.DONE, SAID, SAID) == (
        "it said rebuilt change more than once",
    )


def test_a_value_the_contract_lacks_is_refused():
    assert problems(Stage.VERIFY, Outcome.DONE, ("rebuilt change", "close enough")) == (
        "rebuilt change can't be 'close enough'",
    )
