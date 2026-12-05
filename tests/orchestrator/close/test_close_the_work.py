"""The Warden's close: its three answers, its order, and the race with a cancel (D-109, D-128)."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, ConflictError, Requested
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED, Failing, Spy, closed


def placed(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def cant_close(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_CLOSE
    assert answer.reason == f"{Refusal.CANT_CLOSE.value}: {why.value}"


def cancelled(flow):
    return Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)


def test_a_request_that_came_to_the_warden_is_closed_by_the_warden(flow, came, close):
    assert close() == STORED
    [entry] = flow.of(Closed)
    assert (entry.stage, entry.round, entry.by) == (Stage.PROPOSE, 1, WHO_CLOSED)
    assert placed(flow).closed == entry


def test_the_conveyor_answers_closed_work_as_closed_and_adds_nothing(flow, came, close):
    close()
    before = list(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.CLOSED
    assert step.alert is False
    assert flow.record.kept == before


def test_closed_work_is_never_past_its_limit(flow, came, close):
    close()
    later = flow.now + flow.limits.of(Stage.PROPOSE) * 2
    assert flow.orchestrator.past_limit(flow.work, later) is None


def test_the_close_adds_no_nothing_was_needed_lines(flow, came, close):
    """As a cancel adds none: the work goes no further, and no later stage gets a line."""
    lines = flow.lines()
    close()
    flow.step()
    assert flow.lines() == lines


def test_the_token_is_checked_before_the_record_is_read(flow, came, close, arrival):
    spy = Spy(flow.record)
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    answer = close(arrival(token=unknown), record=spy)
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert spy.calls == []


def test_the_fields_are_checked_before_the_record_is_read(flow, came, close, arrival):
    spy = Spy(flow.record)
    answer = close(arrival(work="  "), record=spy)
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert spy.calls == []


def test_the_record_is_read_before_the_close_is_added_and_after(flow, came, close):
    spy = Spy(flow.record)
    assert close(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


def test_a_work_no_entry_names_is_refused_as_no_such_work(flow, came, close, arrival):
    answer = close(arrival(work="no-such-work"))
    assert answer.refusal is Refusal.NO_SUCH_WORK


def test_a_request_not_yet_in_the_flow_is_couldnt_check(flow, close):
    flow.record.add(
        Requested(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=flow.client,
            at=flow.now,
            text="a page",
            client="client-1",
            member="member-1",
        )
    )
    answer = close()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "hasn't entered the flow" in answer.reason
    assert flow.of(Closed) == []


@pytest.mark.parametrize("on", ["entries", "add"])
def test_a_record_that_fails_is_couldnt_check_with_its_reason(flow, came, close, on):
    answer = close(record=Failing(flow.record, on))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "OSError" in answer.reason
    assert "went away" not in answer.reason
    assert flow.of(Closed) == []


def test_a_second_close_is_refused_as_already_closed(flow, came, close):
    close()
    cant_close(close(), CantClose.CLOSED)
    assert len(flow.of(Closed)) == 1


def test_the_same_close_from_the_same_warden_again_adds_nothing(flow, came, close):
    flow.record.add(closed(flow))
    before = list(flow.record.kept)
    flow.record.add(closed(flow))
    assert flow.record.kept == before


def test_a_cancel_after_a_close_is_refused_as_closed(flow, came, close):
    close()
    assert refusal_to_cancel(placed(flow)) is CantCancel.CLOSED


def test_a_close_after_a_cancel_is_refused_as_cancelled(flow, came, close):
    flow.record.add(cancelled(flow))
    cant_close(close(), CantClose.CANCELLED)
    assert flow.of(Closed) == []


def test_a_close_that_loses_the_race_to_a_cancel_is_refused_and_kept_with_no_effect(
    flow, came, close
):
    """The client's cancel is added between the path's read and its add."""
    first = cancelled(flow)
    answer = close(record=Spy(flow.record, before_add=lambda: flow.record.add(first)))
    cant_close(answer, CantClose.CANCELLED)
    # A reader tells a close with no effect by its place in the record: it's after the cancel.
    [kept] = flow.of(Closed)
    entries = flow.record.entries(flow.work)
    assert entries.index(kept) > entries.index(first)
    place = placed(flow)
    assert (place.cancelled, place.closed) == (first, None)
    assert flow.step().kind is StepKind.CANCELLED


def test_a_close_that_loses_the_race_to_another_close_answers_from_the_record(flow, came, close):
    """Another Warden's close is added between the path's read and its add, in the same place, so
    the add conflicts."""
    other = closed(flow, by=flow.warden)
    answer = close(record=Spy(flow.record, before_add=lambda: flow.record.add(other)))
    cant_close(answer, CantClose.CLOSED)
    assert flow.of(Closed) == [other]


def test_the_record_refuses_a_close_by_another_warden_in_the_same_place(flow, came):
    flow.record.add(closed(flow))
    with pytest.raises(ConflictError):
        flow.record.add(closed(flow, by=flow.warden))


def test_a_cancel_that_loses_the_race_to_a_close_is_kept_with_no_effect(flow, came, close):
    close()
    flow.record.add(cancelled(flow))
    place = placed(flow)
    assert place.cancelled is None
    assert place.closed is not None
    assert flow.step().kind is StepKind.CLOSED
