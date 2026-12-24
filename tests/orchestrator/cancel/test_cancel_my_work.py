"""The "cancel my work" path: its three answers, its order, and the race with Release."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Moved, Requested, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import WHO_CANCELLED


class Spy:
    """A record that counts each call. `then` runs after a call, to add what the conveyor would."""

    def __init__(self, record, then=None):
        self.record = record
        self.calls = []
        self.then = then

    def entries(self, work):
        self.calls.append("entries")
        found = self.record.entries(work)
        return found

    def add(self, entry):
        self.calls.append("add")
        self.record.add(entry)
        if self.then is not None:
            self.then()


def placed(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


class Failing:
    def __init__(self, record, on):
        self.record, self.on = record, on

    def entries(self, work):
        if self.on == "entries":
            raise OSError("the database went away")
        return self.record.entries(work)

    def add(self, entry):
        raise OSError("the database went away")


@pytest.mark.parametrize(
    ("stage", "kind"),
    [
        (Stage.PROPOSE, StepKind.CANCELLED),
        (Stage.DECIDE, StepKind.CANCELLED),
        (Stage.MAKE, StepKind.MOVED),
    ],
)
def test_a_cancel_is_stored_where_the_work_stands_and_the_work_ends(flow, cancel, stage, kind):
    """Before Make, the work stops where it stands. At Make, it moves on to Watch and report
    (D-148)."""
    flow.run_to(stage)
    assert cancel() == STORED
    [entry] = flow.of(Cancelled)
    assert (entry.stage, entry.round, entry.by) == (stage, 1, WHO_CANCELLED)
    assert flow.step().kind is kind


def test_a_cancel_at_verify_waiting_for_acceptance_is_stored(flow, cancel):
    flow.run_to(Stage.VERIFY)
    assert flow.run().kind is StepKind.WAITING
    assert cancel() == STORED
    flow.accept()
    assert flow.run().kind is StepKind.FINISHED
    assert Stage.RELEASE not in [stage for stage, _ in flow.visits()]


def test_a_second_cancel_is_refused_as_already_cancelled(flow, cancel):
    flow.run_to(Stage.MAKE)
    cancel()
    answer = cancel()
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.CANCELLED.value in answer.reason
    assert len(flow.of(Cancelled)) == 1


def test_a_work_no_entry_names_is_refused_as_no_such_work(flow, cancel, arrival):
    answer = cancel(arrival(work="no-such-work"))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NO_SUCH_WORK


def test_a_request_not_yet_in_the_flow_is_couldnt_check(flow, cancel):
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
    answer = cancel()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "hasn't entered the flow" in answer.reason
    assert flow.of(Cancelled) == []


def test_a_cancel_at_intake_before_its_line_is_couldnt_check(flow, cancel):
    """Until Intake's line says which door the work came in by, the door can't be read."""
    flow.run_to(Stage.INTAKE)
    answer = cancel()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "Intake" in answer.reason
    assert flow.of(Cancelled) == []


def test_a_fact_that_cant_be_read_is_couldnt_check_and_adds_nothing(flow, cancel):
    flow.stages[Stage.DECIDE].default_facts = False
    flow.run_to(Stage.MAKE)
    answer = cancel()
    assert answer.taken is Taken.COULDNT_CHECK
    assert "Decide" in answer.reason
    assert flow.of(Cancelled) == []


@pytest.mark.parametrize("on", ["entries", "add"])
def test_a_record_that_fails_is_couldnt_check_with_its_reason(flow, cancel, on):
    flow.run_to(Stage.MAKE)
    answer = cancel(record=Failing(flow.record, on))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "OSError" in answer.reason
    assert "went away" not in answer.reason


def test_the_token_is_checked_before_the_record_is_read(flow, cancel, arrival):
    flow.run_to(Stage.MAKE)
    spy = Spy(flow.record)
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    answer = cancel(arrival(token=unknown), record=spy)
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert spy.calls == []


def test_the_fields_are_checked_before_the_record_is_read(flow, cancel, arrival):
    flow.run_to(Stage.MAKE)
    spy = Spy(flow.record)
    answer = cancel(arrival(work="  "), record=spy)
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert spy.calls == []


def test_the_record_is_read_before_the_cancel_is_added_and_after(flow, cancel):
    flow.run_to(Stage.MAKE)
    spy = Spy(flow.record)
    assert cancel(record=spy) == STORED
    assert spy.calls == ["entries", "add", "entries"]


def test_a_cancel_that_loses_the_race_to_release_is_refused_and_kept_with_no_effect(flow, cancel):
    """The conveyor moves the work to Release between the path's read and its add."""
    flow.run_to(Stage.VERIFY)
    flow.step()
    flow.accept()
    moved = Moved(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now)

    class MovesFirst(Spy):
        def add(self, entry):
            self.record.add(moved)
            super().add(entry)

    answer = cancel(record=MovesFirst(flow.record))
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.RELEASE_STARTED.value in answer.reason
    # A reader tells a cancel with no effect by its place in the record: it's after the move.
    [kept] = flow.of(Cancelled)
    entries = flow.record.entries(flow.work)
    assert entries.index(kept) > entries.index(moved)
    assert placed(flow).cancelled is None
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_a_cancel_that_a_stop_came_in_before_is_stored_and_ends_the_work(flow, cancel):
    """The conveyor stops the work between the path's read and its add. The record reads the work as
    cancelled, so the answer says so. A cancel sent once the work is stopped is refused."""
    flow.run_to(Stage.MAKE)
    stopped = Stopped(
        work=flow.work, stage=Stage.MAKE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )

    class StopsFirst(Spy):
        def add(self, entry):
            self.record.add(stopped)
            super().add(entry)

    assert cancel(record=StopsFirst(flow.record)) == STORED
    [kept] = flow.of(Cancelled)
    entries = flow.record.entries(flow.work)
    assert entries.index(kept) > entries.index(stopped)
    assert (placed(flow).cancelled, placed(flow).stopped) == (kept, None)
    assert flow.run().kind is StepKind.FINISHED


def test_a_cancel_of_work_already_stopped_is_refused_and_adds_nothing(flow, cancel):
    """Until the last release reads a cancel after a stop as this one does (rule 29)."""
    flow.run_to(Stage.MAKE)
    flow.record.add(
        Stopped(
            work=flow.work, stage=Stage.MAKE, round=1, by=flow.instance, at=flow.now, reason="x"
        )
    )
    answer = cancel()
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.STOPPED.value in answer.reason
    assert flow.of(Cancelled) == []


def test_a_cancel_that_loses_the_race_to_another_cancel_is_refused_as_already_cancelled(
    flow, cancel
):
    """Another cancel is added between the path's read and its add, in the same place."""
    flow.run_to(Stage.MAKE)
    other = Cancelled(work=flow.work, stage=Stage.MAKE, round=1, by=flow.client, at=flow.start)

    class OtherFirst(Spy):
        def add(self, entry):
            self.record.add(other)
            super().add(entry)

    answer = cancel(record=OtherFirst(flow.record))
    assert answer.refusal is Refusal.CANT_CANCEL
    assert CantCancel.CANCELLED.value in answer.reason
    assert flow.of(Cancelled) == [other]


def test_a_cancel_that_wins_the_race_to_release_ends_the_work(flow, cancel):
    """The conveyor moves the work to Release just after the path's add."""
    flow.run_to(Stage.VERIFY)
    flow.step()
    flow.accept()
    moved = Moved(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now)
    assert cancel(record=Spy(flow.record, then=lambda: flow.record.add(moved))) == STORED
    assert placed(flow).cancelled is not None
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1][0] is Stage.WATCH_AND_REPORT
    assert flow.stages[Stage.RELEASE].given == []


def test_a_cancel_that_loses_the_race_to_an_unreadable_approval_is_couldnt_check(flow, cancel):
    """Decide's line, whose approval can't be read, is added between the path's read and its add."""
    flow.stages[Stage.DECIDE].default_facts = False
    flow.run_to(Stage.DECIDE)

    class DecidesFirst(Spy):
        def add(self, entry):
            flow.step()
            super().add(entry)

    answer = cancel(record=DecidesFirst(flow.record))
    assert answer.taken is Taken.COULDNT_CHECK
    assert "Decide" in answer.reason
    assert len(flow.of(Cancelled)) == 1
    assert placed(flow).cancelled is None
    assert flow.step().kind is not StepKind.CANCELLED
