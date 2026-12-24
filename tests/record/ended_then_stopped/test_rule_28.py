"""Rule 28: a second close and a retry of a stop at Make, Verify, or Release, a second close at
Watch and report with no stop, and a cancel after a stop are each kept as they are, under their own
key, and read back the same."""

import pytest

from sds.orchestrator.entries import Cancelled, Closed, Moved, Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedRetriedError
from sds.record.samples import CLIENT, INSTANCE, NOON, WARDEN

ACCOUNT = "Watch and report left no round branch"
STAGES = [Stage.MAKE, Stage.VERIFY, Stage.RELEASE]


def kept_and_read(record, work, stage, *made):
    """Work moved to `stage`, then what `made` gives, added to the database and read back."""
    here = {"work": work, "stage": stage, "round": 1, "at": NOON}
    entries = (Moved(**here, by=INSTANCE), *(make(here) for make in made))
    for entry in entries:
        record.add(entry)
        record.add(entry)
    assert record.entries(work) == entries
    place = where_it_stands(work, record.entries(work))
    assert place is not None
    return entries, place


def closed(here):
    return Closed(**here, by=WARDEN)


def stopped(here):
    return Stopped(**here, by=INSTANCE, reason="made up")


def closed_again(here):
    return Closed(**here, by=WARDEN, account=ACCOUNT, ends_stop=1)


def retried(here):
    return Retried(**here, by=WARDEN, call_name="")


def cancelled(here):
    return Cancelled(**here, by=CLIENT)


@pytest.mark.parametrize("stage", STAGES)
def test_rule_28_a_second_close_before_watch_and_report_is_kept_beside_the_first(
    record, work, stage
):
    entries, place = kept_and_read(record, work, stage, closed, stopped, closed_again)
    assert (place.closed, place.closed_again) == (entries[1], entries[3])


@pytest.mark.parametrize("stage", STAGES)
def test_rule_28_a_retry_that_names_a_stop_before_watch_and_report_is_kept(record, work, stage):
    _, place = kept_and_read(record, work, stage, closed, stopped, retried)
    assert (place.stopped, place.closed_again) == (None, None)


@pytest.mark.parametrize("stage", STAGES)
def test_rule_28_a_retry_that_names_no_kept_stop_is_refused(record, work, stage):
    entries, _ = kept_and_read(record, work, stage, closed)
    with pytest.raises(RefusedRetriedError):
        record.add(retried({"work": work, "stage": stage, "round": 1, "at": NOON}))
    assert record.entries(work) == entries


def test_rule_28_a_second_close_with_no_stop_is_kept(record, work):
    entries, place = kept_and_read(record, work, Stage.WATCH_AND_REPORT, closed, closed_again)
    assert place.closed_again == entries[2]


def test_rule_28_a_cancel_after_a_stop_is_kept(record, work):
    entries, place = kept_and_read(record, work, Stage.MAKE, stopped, cancelled)
    assert (place.cancelled, place.stopped) == (entries[2], None)
