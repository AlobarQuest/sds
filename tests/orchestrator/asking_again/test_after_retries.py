"""A call's name after the Warden's retries: `after_retries` counts the retries at the given stage
and round that name no stop, and `chain_after_retries` asks a chain of calls again from the step
whose call a retry names, keeping the names of the steps before it."""

import pytest

from sds.orchestrator.entries import Retried, stop_name
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import after_retries, chain_after_retries, try_name
from tests.orchestrator.asking_again.conftest import FIRST, NAME, PERSON, WORK
from tests.orchestrator.conftest import START

WATCH = Stage.WATCH_AND_REPORT
CHAIN = (("first",), ("second", "third"), ("fourth",))


def after(name, number):
    return f"{name}, after the Warden's retry {number}"


def retried(call_name, stage=WATCH, round=1):
    return Retried(work=WORK, stage=stage, round=round, by=PERSON, at=START, call_name=call_name)


def given(*entries, stage=WATCH, round=1):
    return Given(WORK, stage, round, (FIRST, *entries))


@pytest.mark.parametrize("stage", [Stage.RELEASE, WATCH])
def test_with_no_retry_the_name_is_the_calls_own(stage):
    assert after_retries(given(stage=stage), NAME) == NAME


@pytest.mark.parametrize("stage", [Stage.RELEASE, WATCH])
def test_each_retry_at_the_stage_and_round_counts(stage):
    entries = (retried("a", stage), retried("b", stage))

    assert after_retries(given(*entries, stage=stage), NAME) == after(NAME, 2)


def test_a_retry_at_another_stage_or_round_doesnt_count():
    entries = (retried("a", Stage.RELEASE), retried("b", WATCH, round=2))

    assert after_retries(given(*entries), NAME) == NAME


def test_a_retry_that_lifts_a_stop_at_watch_and_report_renames_nothing():
    entries = (retried(stop_name(1)), retried(stop_name(2)))

    assert after_retries(given(*entries), NAME) == NAME
    assert chain_after_retries(given(*entries), CHAIN) == ("first", "second", "third", "fourth")


def test_with_no_retry_the_chain_keeps_its_names():
    assert chain_after_retries(given(), CHAIN) == ("first", "second", "third", "fourth")


def test_a_retry_of_the_first_call_renames_the_whole_chain():
    names = chain_after_retries(given(retried("first")), CHAIN)

    assert names == tuple(after(name, 1) for name in ("first", "second", "third", "fourth"))


@pytest.mark.parametrize("named", ["second", "third", try_name("third", 2)])
def test_a_retry_of_a_later_call_renames_its_step_and_after_and_keeps_the_ones_before(named):
    names = chain_after_retries(given(retried(named)), CHAIN)

    assert names == ("first", after("second", 1), after("third", 1), after("fourth", 1))


def test_a_second_retry_names_the_call_by_its_name_after_the_first():
    entries = (retried("first"), retried(after("third", 1)))

    names = chain_after_retries(given(*entries), CHAIN)

    assert names == (after("first", 1), after("second", 2), after("third", 2), after("fourth", 2))


def test_a_retry_of_a_name_the_chain_had_before_renames_nothing_again():
    entries = (retried("third"), retried("third"))

    names = chain_after_retries(given(*entries), CHAIN)

    assert names == ("first", after("second", 1), after("third", 1), after("fourth", 1))


def test_a_retry_that_names_no_call_of_the_chain_renames_nothing():
    assert chain_after_retries(given(retried("elsewhere")), CHAIN) == (
        "first",
        "second",
        "third",
        "fourth",
    )
