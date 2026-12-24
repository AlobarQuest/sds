"""Who may close a work, read from where it stands (D-109).

The Warden may close a request that came to them at Propose, and work that SDS raised as stuck at
Release, and work that's stopped or past its time limit at any stage, until the work is closed,
cancelled, or finished. Every other place is refused by name.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.closing import CantClose, refusal_to_close
from sds.orchestrator.entries import (
    CameToTheWarden,
    Cancelled,
    CaseForTheWarden,
    Closed,
    Outcome,
    StageLine,
    Stopped,
)
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stages import LAST, Stage
from tests.orchestrator.close.conftest import came_to_the_warden, closed
from tests.orchestrator.stuck.conftest import stuck_entry


def came(flow):
    return CameToTheWarden(
        work=flow.work,
        stage=Stage.PROPOSE,
        round=1,
        by=flow.model_actor,
        at=flow.start,
        case=CaseForTheWarden.TOO_VAGUE,
    )


def place_at(flow, stage=Stage.PROPOSE, **changes):
    """A request that came to the Warden at Propose, unless `changes` say otherwise."""
    place = Place(
        work=flow.work, stage=stage, round=1, arrived_at=flow.start, came_to_the_warden=came(flow)
    )
    return replace(place, **changes)


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_a_request_that_came_to_the_warden_may_be_closed(flow, case):
    place = place_at(flow, came_to_the_warden=replace(came(flow), case=case))
    assert refusal_to_close(place, None) is None


@pytest.mark.parametrize("stage", list(Stage))
def test_work_that_didnt_come_to_the_warden_is_refused_by_name(flow, stage):
    assert refusal_to_close(place_at(flow, stage, came_to_the_warden=None), None) is (
        CantClose.DIDNT_COME_TO_THE_WARDEN
    )


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def test_a_request_at_decide_is_refused_as_not_come_to_the_warden(flow):
    flow.run_to(Stage.DECIDE)
    assert refusal_to_close(place_of(flow), None) is CantClose.DIDNT_COME_TO_THE_WARDEN


def test_work_something_happened_to_start_is_refused_as_not_come_to_the_warden(flow):
    place = place_at(flow, Stage.DECIDE, came_to_the_warden=None, door=Door.SOMETHING_HAPPENED)
    assert refusal_to_close(place, None) is CantClose.DIDNT_COME_TO_THE_WARDEN


def test_closed_work_is_refused_as_closed(flow):
    assert refusal_to_close(place_at(flow, closed=closed(flow)), None) is CantClose.CLOSED


def test_cancelled_work_is_refused_as_cancelled(flow):
    cancel = Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)
    assert refusal_to_close(place_at(flow, cancelled=cancel), None) is CantClose.CANCELLED


@pytest.mark.parametrize("stage", Stage)
def test_stopped_work_may_be_closed_at_each_stage(flow, stage):
    stop = Stopped(
        work=flow.work, stage=stage, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )
    place = place_at(flow, stage, came_to_the_warden=None, stopped=stop)
    assert refusal_to_close(place, None) is None


@pytest.mark.parametrize("stage", Stage)
def test_work_past_its_limit_may_be_closed_at_each_stage(flow, stage):
    past = PastLimit(flow.work, stage, flow.start, timedelta(hours=1))
    assert refusal_to_close(place_at(flow, stage, came_to_the_warden=None), past) is None


def test_finished_work_is_refused_as_finished(flow):
    line = StageLine(
        work=flow.work,
        stage=LAST,
        round=1,
        by=flow.instance,
        at=flow.now,
        outcome=Outcome.DONE,
        line="done",
    )
    place = place_at(flow, LAST, came_to_the_warden=None, line=line)
    assert place.finished
    assert refusal_to_close(place, None) is CantClose.FINISHED


def test_a_closed_and_cancelled_place_names_the_close_first(flow):
    cancel = Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)
    place = place_at(flow, closed=closed(flow), cancelled=cancel)
    assert refusal_to_close(place, None) is CantClose.CLOSED


def test_the_place_reads_the_close_from_the_record(flow):
    came_to_the_warden(flow)
    flow.record.add(closed(flow))
    place = place_of(flow)
    assert place.closed == closed(flow)
    assert type(place.closed) is Closed
    assert place.cancelled is None


def test_a_close_after_a_stop_before_make_counts_and_lifts_the_stop(flow):
    came_to_the_warden(flow)
    stop = Stopped(
        work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.instance, at=flow.now, reason="stop"
    )
    flow.record.add(stop)
    flow.record.add(closed(flow))
    place = place_of(flow)
    assert place.closed == closed(flow)
    assert place.stopped is None
    assert place.ends_at_once
    assert refusal_to_close(place, None) is CantClose.CLOSED


def stuck_at_release(flow, **changes):
    """Work that SDS raised as stuck at Release, which didn't come to the Warden."""
    place = place_at(flow, Stage.RELEASE, came_to_the_warden=None, stuck=stuck_entry(flow))
    return replace(place, **changes)


@pytest.mark.parametrize("door", Door)
def test_stuck_work_may_be_closed_whichever_door_it_came_in_by(flow, door):
    assert refusal_to_close(stuck_at_release(flow, door=door), None) is None


def test_finished_work_stopped_after_make_is_refused_as_finished(flow):
    line = StageLine(
        work=flow.work,
        stage=LAST,
        round=1,
        by=flow.instance,
        at=flow.now,
        outcome=Outcome.DONE,
        line="done",
    )
    stop = Stopped(
        work=flow.work, stage=LAST, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )
    place = place_at(flow, LAST, came_to_the_warden=None, line=line, stopped=stop)
    assert refusal_to_close(place, None) is CantClose.FINISHED


def test_stuck_and_stopped_work_may_be_closed(flow):
    """D-150: it stopped after Make."""
    stop = Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="stop"
    )
    assert refusal_to_close(stuck_at_release(flow, stopped=stop), None) is None


def test_stuck_and_closed_work_is_refused_as_closed(flow):
    close = closed(flow, stage=Stage.RELEASE)
    assert refusal_to_close(stuck_at_release(flow, closed=close), None) is CantClose.CLOSED
