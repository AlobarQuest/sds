"""The client's cancel counts after a stop, until Release starts, and lifts the stop, as the
Warden's close does (D-150). It's read, and the act refuses stopped work until the last release
reads it too (`test_rule_29.py`)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Stuck
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import deleted
from tests.orchestrator.ended_then_stopped.conftest import cancel, place_of, retry, stop
from tests.orchestrator.lift.conftest import held_work
from tests.orchestrator.stuck_at_watch.conftest import add_refusal, retried_entry, stuck_entry
from tests.orchestrator.watch_and_report.conftest import Outcome, Watching


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE])
def test_before_make_it_ends_the_work_where_it_stands(stage):
    flow = Watching().run_to(stage)
    stop(flow)
    entry = cancel(flow)
    place = place_of(flow)
    assert (place.cancelled, place.stopped, place.at_its_end) == (entry, None, True)
    assert flow.step().kind is StepKind.CANCELLED


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY])
def test_from_make_on_the_work_goes_to_watch_and_report_which_deletes_its_branch(stage):
    watching = Watching()
    flow = watching.run_to(stage)
    stop(flow)
    entry = cancel(flow)
    assert (place_of(flow).cancelled, place_of(flow).stopped) == (entry, None)
    assert watching.run().kind is StepKind.FINISHED
    assert flow.stages[stage].given == []
    [line] = watching.lines()
    assert line.line == deleted(flow)


def test_a_stop_after_it_still_shows():
    flow = Watching().run_to(Stage.MAKE)
    stop(flow)
    cancel(flow)
    later = stop(flow, number=2)
    assert place_of(flow).stopped == later


def test_it_has_no_effect_on_work_a_house_rule_approved():
    watching = Watching()
    flow = watching.flow
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "decided", facts=(APPROVED_BY.said(Approval.A_HOUSE_RULE),)
    )
    watching.run_to(Stage.MAKE)
    entry = stop(flow)
    cancel(flow)
    assert (place_of(flow).cancelled, place_of(flow).stopped) == (None, entry)


def test_it_has_no_effect_once_release_started():
    """The cancel read the record before the move to Release, and was added after it."""
    flow = Watching().run_to(Stage.VERIFY)
    entry = stop(flow)
    kept = flow.record.kept
    cancel(flow)
    kept.insert(-1, Moved(**vars_of(flow), stage=Stage.RELEASE))
    assert (place_of(flow).cancelled, place_of(flow).stopped) == (None, entry)


def vars_of(flow):
    return {"work": flow.work, "round": 1, "by": flow.instance, "at": flow.now}


def stop_then_cancel(flow):
    stop(flow)
    cancel(flow)


def cancel_then_stop_and_retry(flow):
    cancel(flow)
    stop(flow)
    retry(flow)


@pytest.mark.parametrize("lifted_by", [stop_then_cancel, cancel_then_stop_and_retry])
def test_a_retry_of_held_work_whose_rollback_is_stuck_counts_once_its_stop_is_lifted(lifted_by):
    """The default branch still has to follow the app (`Place.rolling_back`)."""
    flow = held_work().flow
    lifted_by(flow)
    assert place_of(flow).rolling_back
    add_refusal(flow)
    flow.record.add(stuck_entry(flow))
    assert isinstance(place_of(flow).stuck, Stuck)
    flow.now += flow.limits.of(Stage.WATCH_AND_REPORT) / 2
    flow.record.add(retried_entry(flow))
    place = place_of(flow)
    assert (place.stuck, place.limit_counts_from) == (None, flow.now)


def test_a_retry_of_stuck_work_while_a_stop_stands_has_no_effect():
    flow = held_work().flow
    cancel(flow)
    add_refusal(flow)
    flow.record.add(stuck_entry(flow))
    stop(flow)
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck is not None
