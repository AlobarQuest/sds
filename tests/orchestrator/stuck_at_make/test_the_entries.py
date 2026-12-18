"""The stuck entry at Make, and what the Warden's retry there names: a stuck entry or a reply
(D-165), and never a stop."""

import pytest

from sds.orchestrator.entries import RETRY_NAMES, STUCK_AT, Replied, Stuck, names_a_stop_at
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import WAITS_AT
from tests.orchestrator.stuck_at_make.conftest import retried_entry, stuck_entry


def test_a_retry_at_make_names_a_stuck_entry_or_a_reply():
    assert RETRY_NAMES[Stage.MAKE] == (Stuck, Replied)


def test_work_is_stuck_and_waits_at_make():
    assert Stage.MAKE in STUCK_AT
    assert Stage.MAKE in WAITS_AT


def test_a_stuck_entry_at_make_names_its_call(flow):
    entry = stuck_entry(flow)
    assert (entry.key.kind, entry.key.stage, entry.key.name) == ("Stuck", Stage.MAKE, "install")


@pytest.mark.parametrize("name", ["", "2", "11", "install"])
def test_a_retry_at_make_never_names_a_stop(flow, name):
    assert not names_a_stop_at(Stage.MAKE, name)
    if name:
        assert not retried_entry(flow, name).names_a_stop


@pytest.mark.parametrize("name", ["2", "11"])
def test_a_stuck_entry_at_make_takes_a_name_that_is_a_stops_elsewhere(flow, name):
    assert stuck_entry(flow, name).call_name == name


@pytest.mark.parametrize("name", ["", "  "])
def test_a_retry_at_make_with_a_blank_name_is_refused(flow, name):
    with pytest.raises(
        ValueError, match="^a retry names the call of the stuck entry or the reply it retries$"
    ):
        retried_entry(flow, name)


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE, Stage.VERIFY])
def test_work_is_stuck_only_at_make_release_or_watch_and_report(flow, stage):
    with pytest.raises(
        ValueError, match="^work is stuck only at Make, Release, or Watch and report$"
    ):
        stuck_entry(flow, stage=stage)


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE])
def test_the_warden_retries_only_at_make_verify_release_or_watch_and_report(flow, stage):
    with pytest.raises(
        ValueError, match="^the Warden retries only at Make, Verify, Release, or Watch and report$"
    ):
        retried_entry(flow, stage=stage)
