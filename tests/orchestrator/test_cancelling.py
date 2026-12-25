"""Who may cancel a work, read from where it stands, and what a cancel does to the conveyor (D-109).

The rules' own cases are in the `test_rule_` files. These are the rest: work something happened to
start, with no approval at Decide (D-114), what can't be read, and which entry wins when a cancel
and the conveyor add at once.
"""

from dataclasses import replace

import pytest

from sds.orchestrator.cancelling import CantCancel, CouldntRead, refusal_to_cancel
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Moved, Outcome, Stopped
from sds.orchestrator.kind_of_work import Approval, Door
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stages import Stage

BEFORE_RELEASE = (Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE, Stage.MAKE, Stage.VERIFY)


def place_at(flow, stage=Stage.MAKE, **changes):
    """Work someone asked for, that the client approved, unless `changes` say otherwise."""
    place = Place(
        work=flow.work,
        stage=stage,
        round=1,
        arrived_at=flow.start,
        decided=Outcome.DONE,
        door=Door.SOMEONE_ASKED,
        approved_by=Approval.THE_CLIENT,
    )
    return replace(place, **changes)


def cancel(flow, by=None):
    """The client's cancel, where the work stands."""
    stage, round = flow.visits()[-1]
    flow.record.add(
        Cancelled(work=flow.work, stage=stage, round=round, by=by or flow.client, at=flow.now)
    )


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


@pytest.mark.parametrize("stage", BEFORE_RELEASE)
@pytest.mark.parametrize("approval", [Approval.THE_CLIENT, Approval.A_DIRECTIVE])
@pytest.mark.parametrize("door", Door)
def test_work_the_client_or_a_directive_approved_may_be_cancelled(flow, stage, approval, door):
    assert refusal_to_cancel(place_at(flow, stage, door=door, approved_by=approval)) is None


@pytest.mark.parametrize("decided", [None, Outcome.NOTHING_NEEDED])
@pytest.mark.parametrize("stage", BEFORE_RELEASE)
def test_work_someone_asked_for_may_be_cancelled_before_anything_approves_it(flow, stage, decided):
    place = place_at(flow, stage, decided=decided, approved_by=None)
    assert refusal_to_cancel(place) is None


@pytest.mark.parametrize("decided", [None, Outcome.NOTHING_NEEDED, Outcome.FAILED])
def test_work_something_happened_to_start_with_no_approval_is_refused_at_decide_not_cancelled(
    flow, decided
):
    place = place_at(flow, door=Door.SOMETHING_HAPPENED, decided=decided, approved_by=None)
    assert refusal_to_cancel(place) is CantCancel.NOT_APPROVED_AT_DECIDE


def test_an_approval_that_cant_be_read_is_couldnt_check(flow):
    for door in Door:
        answer = refusal_to_cancel(place_at(flow, door=door, approved_by=None))
        assert type(answer) is CouldntRead
        assert "Decide" in answer.reason


def test_a_door_that_cant_be_read_is_couldnt_check(flow):
    answer = refusal_to_cancel(place_at(flow, decided=None, door=None, approved_by=None))
    assert type(answer) is CouldntRead
    assert "Intake" in answer.reason


@pytest.mark.parametrize("approval", [Approval.THE_CLIENT, Approval.A_DIRECTIVE])
def test_an_approval_that_allows_it_is_enough_when_the_door_cant_be_read(flow, approval):
    assert refusal_to_cancel(place_at(flow, door=None, approved_by=approval)) is None


@pytest.mark.parametrize(
    ("changes", "refusal"),
    [
        ({"release_started": True}, CantCancel.RELEASE_STARTED),
        ({"stopped": "stopped", "release_started": True}, CantCancel.RELEASE_STARTED),
        ({"stopped": "stopped", "cancelled": "cancelled"}, CantCancel.CANCELLED),
        ({"cancelled": "cancelled"}, CantCancel.CANCELLED),
    ],
)
def test_work_that_is_over_or_released_is_refused_by_name(flow, changes, refusal):
    entries = {
        "stopped": Stopped(
            work=flow.work, stage=Stage.MAKE, round=1, by=flow.instance, at=flow.start, reason="x"
        ),
        "cancelled": Cancelled(
            work=flow.work, stage=Stage.MAKE, round=1, by=flow.client, at=flow.start
        ),
    }
    made = {name: entries.get(value, value) for name, value in changes.items()}
    assert refusal_to_cancel(place_at(flow, **made)) is refusal


def test_finished_work_is_refused_by_name(flow):
    flow.run_accepted()
    assert refusal_to_cancel(place_of(flow)) is CantCancel.FINISHED


def test_a_cancel_at_make_moves_the_work_on_and_make_never_runs(flow):
    """D-148: the work moves on to Watch and report."""
    flow.run_to(Stage.MAKE)
    cancel(flow)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    assert flow.run().kind is StepKind.FINISHED
    assert flow.stages[Stage.MAKE].given == []


def test_a_cancelled_step_is_not_an_alert(flow):
    flow.run_to(Stage.PROPOSE)
    cancel(flow)
    assert flow.step().alert is False


def test_a_cancelled_work_answers_cancelled_whatever_the_wardens_stop_says(flow):
    flow.run_to(Stage.PROPOSE)
    cancel(flow)
    flow.stop.script = lambda stage: None
    assert flow.step().kind is StepKind.CANCELLED


def test_a_move_to_release_after_a_cancel_lost_the_race(flow):
    """The conveyor read the record before the cancel, and moved the work after it."""
    flow.run_to(Stage.VERIFY)
    flow.step()
    flow.accept()
    cancel(flow)
    flow.record.add(
        Moved(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now)
    )
    place = place_of(flow)
    assert place.cancelled is not None
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    assert (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED) in flow.lines()
    assert flow.stages[Stage.RELEASE].given == []


def test_a_cancel_after_the_move_to_release_lost_the_race(flow):
    """The cancel read the record before the move, and was added after it."""
    flow.run_to(Stage.VERIFY)
    flow.step()
    flow.accept()
    assert flow.step().kind is StepKind.MOVED
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.VERIFY, round=1, by=flow.client, at=flow.now)
    )
    place = place_of(flow)
    assert place.cancelled is None
    assert place.release_started is True
    assert refusal_to_cancel(place) is CantCancel.RELEASE_STARTED
    assert flow.run_accepted().kind is StepKind.FINISHED


def test_a_stop_after_a_cancel_still_shows(flow):
    flow.run_to(Stage.MAKE)
    cancel(flow)
    flow.record.add(
        Stopped(
            work=flow.work, stage=Stage.MAKE, round=1, by=flow.instance, at=flow.now, reason="x"
        )
    )
    assert flow.step().kind is StepKind.STOPPED


def test_a_cancel_after_a_stop_counts_and_lifts_it(flow):
    flow.run_to(Stage.MAKE)
    flow.record.add(
        Stopped(
            work=flow.work, stage=Stage.MAKE, round=1, by=flow.instance, at=flow.now, reason="x"
        )
    )
    cancel(flow)
    place = place_of(flow)
    assert (place.cancelled, place.stopped) == (flow.of(Cancelled)[0], None)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)


def test_work_that_needed_nothing_has_reached_release_and_is_finished(flow):
    """Its later stages each have a "nothing was needed" line, and it moved to the last stage."""
    flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    flow.run_to(Stage.WATCH_AND_REPORT)
    assert flow.step().kind is StepKind.RAN
    place = place_of(flow)
    assert place.release_started is True
    assert refusal_to_cancel(place) is CantCancel.FINISHED


def test_a_cancel_is_never_at_release(flow):
    """A cancel at Watch and report is of held work only, which the record checks (D-156)."""
    with pytest.raises(ValueError, match="isn't Release"):
        Cancelled(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.client, at=flow.start)
