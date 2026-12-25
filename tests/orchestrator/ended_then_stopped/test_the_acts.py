"""The Warden's close and retry of work that had ended and then stopped, or run late at Watch and
report, and the client's cancel of stopped work: what each adds, where it's refused, and an act that
loses a race, which has no effect."""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED, Refusal, refused
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Moved, Outcome, Retried, Stopped
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.lift_the_hold import refusal_to_lift
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.cancel.conftest import WHO_CANCELLED
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken, Spy
from tests.orchestrator.closed_entry_text.conftest import (
    MADE,
    NO_LINE,
    TOKEN,
    VERIFY_HAD,
    cancel,
    close,
)
from tests.orchestrator.ended_after_make.conftest import (
    ENDED_AT,
    ENDED_AT_IDS,
    deleted,
    ended_at,
    lines_at,
)
from tests.orchestrator.ended_then_stopped import conftest as by_hand
from tests.orchestrator.ended_then_stopped.conftest import place_of, stop
from tests.orchestrator.lift.conftest import held_work
from tests.orchestrator.watch_and_report.conftest import Watching

PAST = timedelta(hours=1, seconds=1)
CLOSE_REFUSED = {
    "closed": refused(Refusal.CANT_CLOSE, CantClose.CLOSED.value),
    "cancelled": refused(Refusal.CANT_CLOSE, CantClose.CANCELLED.value),
}
RETRY_REFUSED = {
    "closed": refused(Refusal.CANT_RETRY, CantRetry.CLOSED.value),
    "cancelled": refused(Refusal.CANT_RETRY, CantRetry.CANCELLED.value),
}
CLOSED = CLOSE_REFUSED["closed"]
ACCOUNTS = {Stage.MAKE: MADE, Stage.VERIFY: f"{VERIFY_HAD}; {NO_LINE}"}
BEFORE_RELEASE = [Stage.PROPOSE, Stage.DECIDE, Stage.MAKE, Stage.VERIFY]

each_ending = pytest.mark.parametrize(("stage", "how"), ENDED_AT, ids=ENDED_AT_IDS)
each_way = pytest.mark.parametrize("how", ["closed", "cancelled"])


def retry(flow, record=None, round=1):
    return retry_the_work(
        record or flow.record,
        KnowsOneToken(TOKEN),
        RetryArrival(work=flow.work, token=TOKEN, at=flow.now, round=round),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


def ended_then_stopped(stage, how):
    watching = ended_at(stage, how)
    stop(watching.flow)
    return watching


def at_watch_and_report(how):
    watching = ended_at(Stage.VERIFY, how)
    watching.run_to(Stage.WATCH_AND_REPORT)
    return watching


def ended_then_late(how):
    watching = at_watch_and_report(how)
    watching.flow.now += PAST
    return watching


def left(flow):
    return f"Watch and report left the round branch {round_branch(flow.work_name(), 1)}"


# Ended, then stopped at Make, Verify, or Release.


@each_ending
def test_the_wardens_close_ends_ended_work_where_it_stopped(stage, how):
    watching = ended_then_stopped(stage, how)
    flow = watching.flow
    kept = list(flow.record.kept)

    assert close(flow) == STORED

    assert flow.record.kept[:-1] == kept
    entry = flow.record.kept[-1]
    assert isinstance(entry, Closed)
    assert (entry.by, entry.stage, entry.round, entry.ends_stop) == (WHO_CLOSED, stage, 1, 1)
    assert entry.account == left(flow)
    assert watching.run().kind is StepKind.CLOSED
    assert flow.stages[stage].given == []
    assert flow.record.kept == [*kept, entry]


@each_ending
def test_the_wardens_retry_lifts_the_stop_and_the_work_goes_on_to_watch_and_report(stage, how):
    watching = ended_then_stopped(stage, how)
    flow = watching.flow
    kept = list(flow.record.kept)

    assert retry(flow) == STORED

    assert flow.record.kept[:-1] == kept
    entry = flow.record.kept[-1]
    assert isinstance(entry, Retried)
    assert (entry.by, entry.stage, entry.round, entry.names_a_stop) == (WHO_CLOSED, stage, 1, True)
    assert watching.run().kind is StepKind.FINISHED
    assert flow.stages[stage].given == []
    assert lines_at(flow, stage) == []
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(flow))


@each_ending
def test_a_close_that_loses_to_the_retry_of_its_stop_has_no_effect(stage, how):
    watching = ended_then_stopped(stage, how)
    flow = watching.flow
    answer = close(flow, record=Spy(flow.record, before_add=lambda: retry(flow)))
    assert answer == CLOSE_REFUSED[how]
    assert place_of(flow).closed_again is None
    assert watching.run().kind is StepKind.FINISHED


@each_ending
def test_a_close_that_loses_to_a_retry_and_the_move_after_it_has_no_effect(stage, how):
    watching = ended_then_stopped(stage, how)
    flow = watching.flow

    def retried_and_moved():
        assert retry(flow) == STORED
        assert flow.step().kind is StepKind.MOVED

    assert close(flow, record=Spy(flow.record, before_add=retried_and_moved)) == CLOSE_REFUSED[how]
    assert (place_of(flow).stage, place_of(flow).closed_again) == (Stage.WATCH_AND_REPORT, None)
    assert watching.run().kind is StepKind.FINISHED


@each_ending
def test_a_retry_that_loses_to_the_second_close_has_no_effect(stage, how):
    flow = ended_then_stopped(stage, how).flow
    answer = retry(flow, record=Spy(flow.record, before_add=lambda: close(flow)))
    assert answer == RETRY_REFUSED["closed"]
    assert place_of(flow).closed_again is not None
    assert flow.step().kind is StepKind.CLOSED


@each_ending
def test_with_no_stop_neither_act_is_taken_before_watch_and_report(stage, how):
    """The work goes on by itself, however long it stood there."""
    flow = ended_at(stage, how).flow
    flow.now += PAST
    kept = list(flow.record.kept)
    assert (close(flow), retry(flow)) == (CLOSE_REFUSED[how], RETRY_REFUSED[how])
    assert flow.record.kept == kept


# Ended, then late at Watch and report with no stop.


@each_way
def test_the_wardens_close_ends_late_ended_work(how):
    watching = ended_then_late(how)
    flow = watching.flow

    assert close(flow) == STORED

    entry = flow.record.kept[-1]
    assert isinstance(entry, Closed)
    assert (entry.by, entry.stage, entry.ends_stop) == (WHO_CLOSED, Stage.WATCH_AND_REPORT, 1)
    assert entry.account == left(flow)
    assert flow.orchestrator.past_limit(flow.work, flow.now) is None
    assert watching.run().kind is StepKind.CLOSED
    assert (watching.lines(), watching.github.placed) == ([], [])


@each_way
def test_within_the_limit_it_isnt_closed_again_and_late_it_isnt_retried(how):
    flow = at_watch_and_report(how).flow
    flow.now += flow.limits.of(Stage.WATCH_AND_REPORT)
    kept = list(flow.record.kept)
    assert close(flow) == CLOSE_REFUSED[how]
    flow.now += PAST
    assert retry(flow) == RETRY_REFUSED[how]
    assert flow.record.kept == kept


@each_way
def test_a_close_of_late_work_that_a_stop_came_in_before_ends_that_stop(how):
    flow = ended_then_late(how).flow
    assert close(flow, record=Spy(flow.record, before_add=lambda: stop(flow))) == STORED
    assert (place_of(flow).closed_again, place_of(flow).stopped) == (flow.record.kept[-1], None)


@each_way
def test_a_close_of_late_work_that_loses_to_a_stop_and_its_retry_has_no_effect(how):
    watching = ended_then_late(how)
    flow = watching.flow

    def stopped_and_retried():
        stop(flow)
        assert retry(flow) == STORED

    answer = close(flow, record=Spy(flow.record, before_add=stopped_and_retried))
    assert answer == CLOSE_REFUSED[how]
    assert place_of(flow).closed_again is None
    flow.now += PAST
    assert close(flow) == STORED
    assert flow.record.kept[-1].ends_stop == 2


@each_way
def test_a_close_of_late_work_that_finished_first_has_no_effect(how):
    watching = ended_then_late(how)
    flow = watching.flow
    assert close(flow, record=Spy(flow.record, before_add=watching.run)) == CLOSE_REFUSED[how]
    assert (place_of(flow).closed_again, place_of(flow).finished) == (None, True)


def test_a_hold_outlasts_the_second_close_of_late_held_work():
    """Rule 36: the work ends, and its change stays held until the Warden lifts the hold."""
    flow = held_work().flow
    assert close(flow) == STORED
    flow.now += PAST
    assert close(flow) == STORED
    place = place_of(flow)
    assert place.at_its_end
    assert place.held_unlifted is not None
    assert refusal_to_lift(place, place.round, flow.record.entries(flow.work)) is None


def test_a_first_close_of_late_held_work_that_loses_to_the_cancel_is_refused_by_name():
    """The same close would now be taken as a second close, and this one wasn't sent as one."""
    flow = held_work().flow
    flow.now += PAST
    answer = close(flow, record=Spy(flow.record, before_add=lambda: cancel(flow)))
    assert answer == CLOSE_REFUSED["cancelled"]
    assert (place_of(flow).closed, place_of(flow).closed_again) == (None, None)


# Stopped, then cancelled by the client.


@pytest.mark.parametrize("stage", BEFORE_RELEASE)
def test_the_client_cancels_their_stopped_work(stage):
    watching = Watching()
    flow = watching.run_to(stage)
    stop(flow)

    assert cancel(flow) == STORED

    entry = flow.record.kept[-1]
    assert isinstance(entry, Cancelled)
    assert (entry.by, entry.stage, entry.round) == (WHO_CANCELLED, stage, 1)
    assert entry.account == ACCOUNTS.get(stage)
    ended = StepKind.FINISHED if stage in (Stage.MAKE, Stage.VERIFY) else StepKind.CANCELLED
    assert watching.run().kind is ended
    assert flow.stages[stage].given == []


@pytest.mark.parametrize("stage", [Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_once_release_starts_stopped_work_isnt_cancelled(stage):
    flow = Watching().run_to(stage)
    stop(flow)
    assert cancel(flow) == refused(Refusal.CANT_CANCEL, CantCancel.RELEASE_STARTED.value)
    assert flow.of(Cancelled) == []


def test_a_cancel_of_stopped_work_that_loses_to_the_wardens_close_has_no_effect():
    flow = Watching().run_to(Stage.MAKE)
    stop(flow)
    answer = cancel(flow, record=Spy(flow.record, before_add=lambda: close(flow)))
    assert answer == refused(Refusal.CANT_CANCEL, CantCancel.CLOSED.value)
    assert (place_of(flow).cancelled, place_of(flow).closed) == (None, flow.of(Closed)[0])


def test_a_close_of_stopped_work_that_loses_to_the_clients_cancel_has_no_effect():
    flow = Watching().run_to(Stage.MAKE)
    stop(flow)
    answer = close(flow, record=Spy(flow.record, before_add=lambda: cancel(flow)))
    assert answer == CLOSE_REFUSED["cancelled"]
    assert (place_of(flow).cancelled, place_of(flow).closed) == (flow.of(Cancelled)[0], None)


def test_a_cancel_of_stopped_work_that_loses_to_the_move_to_release_has_no_effect():
    flow = Watching().run_to(Stage.VERIFY)
    entry = stop(flow)
    moved = Moved(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now)
    answer = cancel(flow, record=Spy(flow.record, before_add=lambda: flow.record.add(moved)))
    assert answer == refused(Refusal.CANT_CANCEL, CantCancel.RELEASE_STARTED.value)
    assert (place_of(flow).cancelled, place_of(flow).stopped) == (None, entry)


def test_stopped_work_a_house_rule_approved_isnt_the_clients_to_cancel():
    watching = Watching()
    flow = watching.flow
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "decided", facts=(APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    )
    watching.run_to(Stage.MAKE)
    stop(flow)
    assert cancel(flow) == refused(Refusal.CANT_CANCEL, CantCancel.A_HOUSE_RULE.value)
    assert flow.of(Cancelled) == []


def test_work_cancelled_after_a_stop_and_stopped_again_is_closed_by_the_warden():
    """The stop after the cancel is the second at its place, so the close names it by its number."""
    flow = Watching().run_to(Stage.MAKE)
    stop(flow)
    assert cancel(flow) == STORED
    by_hand.stop(flow, number=2)
    assert close(flow) == STORED
    assert flow.record.kept[-1].ends_stop == 2
    assert [entry.number for entry in flow.of(Stopped)] == [1, 2]
    assert flow.step().kind is StepKind.CLOSED
