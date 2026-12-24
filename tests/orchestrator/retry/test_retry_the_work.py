"""The Warden's retry: its three answers, its order, and its races (D-127, D-128)."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Stopped
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED, Failing, Spy, came_to_the_warden, closed
from tests.orchestrator.retry.conftest import place_of, retries_of
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry, stuck_entry

# Not the stuck fixture's own call name, so a retry that names it read it from the stuck entry.
CALL = "merge-the-candidate"


def cant_retry(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_RETRY
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {why.value}"


def stuck_again(flow, call_name):
    add_refusal(flow, call_name)
    entry = stuck_entry(flow, call_name)
    flow.record.add(entry)
    return entry


def test_stuck_work_is_retried_by_the_warden_at_release_in_its_round(flow, stuck, retry):
    raised = stuck(CALL)
    assert retry() == STORED
    [entry] = retries_of(flow)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, raised.round, WHO_CLOSED)
    assert entry.call_name == CALL
    assert place_of(flow).stuck is None


@pytest.mark.parametrize("round", [2, 3])
def test_a_retry_of_stuck_work_naming_another_round_is_refused_and_adds_nothing(
    flow, stuck, retry, arrival, round
):
    stuck()
    kept = list(flow.record.kept)
    cant_retry(retry(arrival(round=round)), CantRetry.ANOTHER_ROUND)
    assert flow.record.kept == kept


def test_retried_work_isnt_stuck_on_the_conveyor(flow, stuck, retry):
    stuck()
    retry()
    assert flow.step().kind is not StepKind.STUCK


def test_the_retry_names_the_last_stuck_entry_that_stands(flow, stuck, retry):
    """Two stuck entries stand in the round: the retry names the later, and the earlier stands."""
    first = stuck()
    stuck_again(flow, CALL)
    assert retry() == STORED
    assert [entry.call_name for entry in retries_of(flow)] == [CALL]
    assert place_of(flow).stuck == first


def test_a_second_retry_then_names_the_earlier_stuck_entry(flow, stuck, retry):
    first = stuck()
    stuck_again(flow, CALL)
    retry()
    assert retry() == STORED
    assert [entry.call_name for entry in retries_of(flow)] == [CALL, first.call_name]
    assert place_of(flow).stuck is None


def test_a_retry_sent_again_is_refused_as_not_stuck_and_adds_nothing(flow, stuck, retry):
    stuck()
    assert retry() == STORED
    cant_retry(retry(), CantRetry.NOT_STUCK_OR_WAITING)
    assert len(retries_of(flow)) == 1


def test_a_retry_a_new_stuck_entry_and_a_retry_add_one_retry_for_each(flow, stuck, retry):
    first = stuck()
    retry()
    stuck_again(flow, CALL)
    assert retry() == STORED
    assert [entry.call_name for entry in retries_of(flow)] == [first.call_name, CALL]
    assert place_of(flow).stuck is None


def test_work_at_release_that_isnt_stuck_is_refused_as_not_stuck(flow, retry):
    flow.run_to(Stage.RELEASE)
    cant_retry(retry(), CantRetry.NOT_STUCK_OR_WAITING)
    assert retries_of(flow) == []


def test_closed_work_with_no_stuck_entry_is_refused_as_closed(flow, retry):
    came_to_the_warden(flow)
    flow.record.add(closed(flow))
    cant_retry(retry(), CantRetry.CLOSED)
    assert retries_of(flow) == []


def test_closed_stuck_work_is_refused_as_closed(flow, stuck, retry):
    stuck()
    flow.record.add(closed(flow, stage=Stage.RELEASE))
    assert place_of(flow).stuck is not None
    cant_retry(retry(), CantRetry.CLOSED)
    assert retries_of(flow) == []


def test_cancelled_work_is_refused_as_cancelled(flow, retry):
    flow.run_to(Stage.PROPOSE)
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)
    )
    cant_retry(retry(), CantRetry.CANCELLED)
    assert retries_of(flow) == []


def test_stopped_stuck_work_is_refused_as_not_built_yet(flow, stuck, retry):
    stuck()
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="a stop",
        )
    )
    cant_retry(retry(), CantRetry.STOPPED)
    assert retries_of(flow) == []


def test_finished_work_is_refused_as_finished(flow, retry):
    flow.run_accepted()
    assert place_of(flow).finished
    cant_retry(retry(), CantRetry.FINISHED)
    assert retries_of(flow) == []


def test_a_retry_that_loses_the_race_to_a_close_is_refused_and_kept_with_no_effect(
    flow, stuck, retry
):
    """The Warden's close is added between the path's read and its add."""
    stuck()
    first = closed(flow, stage=Stage.RELEASE)
    answer = retry(record=Spy(flow.record, before_add=lambda: flow.record.add(first)))
    cant_retry(answer, CantRetry.CLOSED)
    # A reader tells a retry with no effect by its place in the record: it's after the close.
    [kept] = retries_of(flow)
    entries = flow.record.entries(flow.work)
    assert entries.index(kept) > entries.index(first)
    assert place_of(flow).closed == first
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1][0] is Stage.WATCH_AND_REPORT


def test_a_retry_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect(
    flow, stuck, retry
):
    """The Warden's stop is added between the path's read and its add."""
    raised = stuck()
    before = flow.record.entries(flow.work)
    stop = Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )
    answer = retry(record=Spy(flow.record, before_add=lambda: flow.record.add(stop)))
    cant_retry(answer, CantRetry.STOPPED)
    # The retry is kept after the stop, and nothing before it is edited or removed.
    [kept] = retries_of(flow)
    assert flow.record.entries(flow.work) == (*before, stop, kept)
    assert place_of(flow).stuck == raised


def test_a_retry_that_loses_the_race_to_another_retry_and_a_stop_is_refused_as_stopped(
    flow, stuck, retry
):
    """Another Warden's retry of the same stuck entry, and then the Warden's stop, are added
    between the path's read and its add. The stuck entry no longer stands, but the stop came after
    the path's read, so the path's retry isn't stored."""
    stuck()
    other = retried_entry(flow, by=flow.warden)
    stop = Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )

    def both():
        flow.record.add(other)
        flow.record.add(stop)

    answer = retry(record=Spy(flow.record, before_add=both))
    cant_retry(answer, CantRetry.STOPPED)
    assert retries_of(flow) == [other]


def test_a_retry_that_loses_the_race_to_another_wardens_retry_answers_from_the_record(
    flow, stuck, retry
):
    """Another Warden's retry of the same stuck entry is added between the path's read and its
    add, so the add conflicts. The record reads the work as retried, so the answer is stored, and
    the record holds the other Warden's retry only."""
    stuck()
    other = retried_entry(flow, by=flow.warden)
    answer = retry(record=Spy(flow.record, before_add=lambda: flow.record.add(other)))
    assert answer == STORED
    assert retries_of(flow) == [other]


def test_the_token_is_checked_before_the_record_is_read(flow, stuck, retry, arrival):
    stuck()
    spy = Spy(flow.record)
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    answer = retry(arrival(token=unknown), record=spy)
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert spy.calls == []


def test_the_fields_are_checked_before_the_record_is_read(flow, stuck, retry, arrival):
    stuck()
    spy = Spy(flow.record)
    answer = retry(arrival(work="  "), record=spy)
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert spy.calls == []


def test_the_record_is_read_before_the_retry_is_added_and_after(flow, stuck, retry):
    stuck()
    spy = Spy(flow.record)
    assert retry(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


def test_a_work_no_entry_names_is_refused_as_no_such_work(flow, stuck, retry, arrival):
    stuck()
    answer = retry(arrival(work="no-such-work"))
    assert answer.refusal is Refusal.NO_SUCH_WORK


@pytest.mark.parametrize("on", ["entries", "add"])
def test_a_record_that_fails_is_couldnt_check_with_its_reason(flow, stuck, retry, on):
    stuck()
    answer = retry(record=Failing(flow.record, on))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "OSError" in answer.reason
    assert "went away" not in answer.reason
    assert retries_of(flow) == []


def test_a_retry_of_work_that_isnt_stuck_never_makes_an_entry(flow, retry, monkeypatch):
    """If who may retry ever lets work that isn't stuck through, the retry raises rather than add an
    entry that names no stuck call."""
    flow.run_to(Stage.RELEASE)
    monkeypatch.setattr(
        "sds.orchestrator.retry_the_work.refusal_to_retry",
        lambda place, past, kept, draft_tries: None,
    )
    with pytest.raises(
        ValueError, match="^only stuck work, or work with a reply where it stands, is retried$"
    ):
        retry()
    assert retries_of(flow) == []
