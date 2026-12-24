"""The stuck entry at Watch and report, and what the Warden's retry there names: a stop when its
call name is a stop's name (D-153), and a stuck entry otherwise (D-158). At Release a retry names
no stop by a number. So that one name never means both, a stuck entry at Watch and report never
takes a stop's name."""

import pytest

from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck_at_watch.conftest import retried_entry, stuck_entry


def test_a_stuck_entry_at_watch_and_report_names_its_call(flow):
    entry = stuck_entry(flow)
    assert (entry.key.kind, entry.key.stage, entry.key.name) == (
        "Stuck",
        Stage.WATCH_AND_REPORT,
        "revert",
    )


@pytest.mark.parametrize("name", ["2", "11"])
def test_a_stuck_entry_at_watch_and_report_with_a_stops_name_is_refused(flow, name):
    with pytest.raises(
        ValueError, match="^a stuck entry at Watch and report never has a stop's name$"
    ):
        stuck_entry(flow, name)


@pytest.mark.parametrize("name", ["revert", "1", "02", " 2", "0", "-2"])
def test_a_stuck_entry_at_watch_and_report_takes_any_other_name(flow, name):
    assert stuck_entry(flow, name).call_name == name


@pytest.mark.parametrize("name", ["", "2", "11"])
def test_a_retry_at_watch_and_report_with_a_stops_name_names_a_stop(flow, name):
    assert retried_entry(flow, name).names_a_stop


@pytest.mark.parametrize("name", ["2", "11", "revert"])
def test_a_retry_at_release_names_no_stop_by_a_number(flow, name):
    assert not retried_entry(flow, name, stage=Stage.RELEASE).names_a_stop


@pytest.mark.parametrize("name", ["  "])
def test_a_retry_at_watch_and_report_with_a_blank_name_is_refused(flow, name):
    with pytest.raises(
        ValueError,
        match="^a retry names the call of the stuck entry or the reply it retries$",
    ):
        retried_entry(flow, name)


def test_a_name_of_any_length_of_digits_is_read_without_raising(flow):
    name = "9" * 5000
    assert retried_entry(flow, name).names_a_stop
    with pytest.raises(ValueError, match="never has a stop's name"):
        stuck_entry(flow, name)
