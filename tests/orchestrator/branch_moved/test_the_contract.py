"""The contract of the fact that says why Release failed: only Release says it, only on a failed
line, once, and only with the value the contract holds. A branch move doesn't end the work."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import (
    KIND_FACTS,
    WHY_RELEASE_FAILED,
    WhyReleaseFailed,
    WhyTheWorkEnds,
)
from sds.orchestrator.stage_contract import Given, Returned, contract_problems
from sds.orchestrator.stages import Stage
from tests.orchestrator.branch_moved.conftest import MOVED, UNREADABLE


def problems(stage, outcome, *facts):
    given = Given("work-1", stage, 1, ())
    return contract_problems(given, Returned(outcome, "a line", facts=facts))


def test_the_facts_name_and_value_are_the_models_words():
    assert MOVED == ("why Release failed", "the default branch moved")
    assert [member.value for member in WhyReleaseFailed] == [
        "the default branch moved",
        "a check after the switch didn't pass, and the old value is back",
    ]
    assert WHY_RELEASE_FAILED in KIND_FACTS
    assert "the default branch moved" not in {member.value for member in WhyTheWorkEnds}


def test_release_may_say_it_on_a_failed_line():
    assert problems(Stage.RELEASE, Outcome.FAILED, MOVED) == ()


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
def test_release_saying_it_on_another_outcome_is_refused(outcome):
    assert problems(Stage.RELEASE, outcome, MOVED) == (
        "why Release failed is said only when Release failed",
    )


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.RELEASE])
def test_another_stage_saying_it_is_refused(stage):
    assert problems(stage, Outcome.FAILED, MOVED) == (
        f"{stage.value} can't say why Release failed; only Release does",
    )


def test_saying_it_twice_is_refused():
    assert problems(Stage.RELEASE, Outcome.FAILED, MOVED, MOVED) == (
        "it said why Release failed more than once",
    )


def test_a_value_the_contract_lacks_is_refused():
    assert problems(Stage.RELEASE, Outcome.FAILED, UNREADABLE) == (
        "why Release failed can't be 'a made-up reason'",
    )
