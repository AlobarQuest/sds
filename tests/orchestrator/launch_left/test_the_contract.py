"""The contract for a stage that says a launch was left (D-165 A): only with Make's done line or
Make's "nothing was needed" line, and only with why, refused or couldn't check."""

import pytest

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome, WhyLeft
from sds.orchestrator.stage_contract import (
    LEFT_NOT_A_WHY,
    LEFT_NOT_MAKES_LINE,
    Given,
    Hold,
    Making,
    Returned,
    contract_problems,
)
from sds.orchestrator.stages import Stage
from tests.orchestrator.made.conftest import CANDIDATE

WORK = "work-1"
LINE = "Make made the candidate, and the launch was left for the landlord's time limit"


def given(stage=Stage.MAKE):
    return Given(WORK, stage, 1, ())


@pytest.mark.parametrize("why", list(WhyLeft))
def test_makes_done_line_may_say_a_launch_was_left(why):
    assert contract_problems(given(), Returned(Outcome.DONE, LINE, left=why)) == ()


@pytest.mark.parametrize("why", list(WhyLeft))
def test_makes_nothing_was_needed_line_may_say_a_launch_was_left(why):
    assert contract_problems(given(), Returned(Outcome.NOTHING_NEEDED, LINE, left=why)) == ()


@pytest.mark.parametrize(
    ("stage", "outcome"),
    [
        (stage, outcome)
        for stage in Stage
        if stage is not Stage.MAKE
        for outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED)
    ],
)
def test_no_other_stage_says_a_launch_was_left(stage, outcome):
    returned = Returned(outcome, LINE, left=WhyLeft.REFUSED)
    assert LEFT_NOT_MAKES_LINE in contract_problems(given(stage), returned)


@pytest.mark.parametrize(
    "returned",
    [
        Returned(Outcome.FAILED, LINE, left=WhyLeft.REFUSED),
        Returned(
            Outcome.CALL,
            LINE,
            call=ModuleCall(name="a call", ask="?", module="module-1"),
            left=WhyLeft.REFUSED,
        ),
        Returned(Outcome.STUCK, LINE, stuck_on="a call", left=WhyLeft.REFUSED),
        Returned(Outcome.HELD, LINE, held=Hold("a read", None), left=WhyLeft.REFUSED),
        Returned(Outcome.MADE, LINE, made=Making("a call", CANDIDATE), left=WhyLeft.COULDNT_CHECK),
    ],
    ids=lambda returned: returned.outcome.name,
)
def test_no_outcome_but_done_or_nothing_needed_says_a_launch_was_left(returned):
    assert LEFT_NOT_MAKES_LINE in contract_problems(given(), returned)


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
@pytest.mark.parametrize("why", ["refused", WhyLeft.REFUSED.value, Outcome.DONE, 1])
def test_a_launch_left_says_why_as_one_of_the_two(why, outcome):
    returned = Returned(outcome, LINE, left=why)
    assert contract_problems(given(), returned) == (LEFT_NOT_A_WHY,)
