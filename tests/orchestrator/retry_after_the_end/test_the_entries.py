"""D-153's entries: a stop is numbered at its place, and the Warden's retry at Watch and report
names a stop there by that name. The first stop at a place keeps the name "", as every stop stored
before stops were numbered has it."""

import pytest

from sds.orchestrator.entries import Retried, Stopped
from sds.orchestrator.stages import Stage

WATCH = {"work": "work-1", "stage": Stage.WATCH_AND_REPORT, "round": 1}


def stop(flow, **changes):
    values = WATCH | {"at": flow.now, "reason": "a stop"} | changes
    return Stopped(**values, by=flow.instance)


def retry(flow, call_name, **changes):
    return Retried(**(WATCH | {"at": flow.now} | changes), by=flow.warden, call_name=call_name)


def test_a_stop_is_the_first_at_its_place_unless_it_says_otherwise(flow):
    assert stop(flow).number == 1
    assert stop(flow).name == ""


@pytest.mark.parametrize(("number", "name"), [(1, ""), (2, "2"), (11, "11")])
def test_a_later_stop_is_named_by_its_number(flow, number, name):
    assert stop(flow, number=number).name == name
    assert stop(flow, number=number).key.name == name


@pytest.mark.parametrize("number", [0, -1, "2", None, True, 1.0])
def test_a_stop_numbered_with_anything_but_a_whole_number_from_1_is_refused(flow, number):
    with pytest.raises(ValueError, match="^a stop's number is a whole number from 1$"):
        stop(flow, number=number)


def test_two_stops_at_one_place_are_two_entries(flow):
    assert stop(flow).key != stop(flow, number=2).key


@pytest.mark.parametrize("name", ["", "2", "11"])
def test_a_retry_at_watch_and_report_names_a_stop(flow, name):
    assert retry(flow, name).name == name


@pytest.mark.parametrize("name", ["1", "02", " 2", "merge", "0", "-2"])
def test_a_retry_at_watch_and_report_with_any_other_name_names_no_stop(flow, name):
    """It names a stuck entry there (D-158)."""
    assert not retry(flow, name).names_a_stop


@pytest.mark.parametrize("name", [None, 2])
def test_a_retry_at_watch_and_report_with_a_name_that_isnt_text_is_refused(flow, name):
    with pytest.raises(
        ValueError,
        match="^a retry names the call of the stuck entry or the reply it retries$",
    ):
        retry(flow, name)


@pytest.mark.parametrize(
    "stage",
    [
        stage
        for stage in Stage
        if stage not in (Stage.MAKE, Stage.VERIFY, Stage.RELEASE, Stage.WATCH_AND_REPORT)
    ],
)
def test_a_retry_anywhere_but_make_verify_release_or_watch_and_report_is_refused(flow, stage):
    with pytest.raises(
        ValueError, match="^the Warden retries only at Make, Verify, Release, or Watch and report$"
    ):
        retry(flow, "", stage=stage)


def test_a_retry_at_watch_and_report_names_a_stop_and_one_at_release_doesnt(flow):
    assert retry(flow, "").names_a_stop
    assert not retry(flow, "merge", stage=Stage.RELEASE).names_a_stop
