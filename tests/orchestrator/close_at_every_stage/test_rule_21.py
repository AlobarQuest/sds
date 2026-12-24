"""Work never waits silently, and any of it can be ended (rule 21): the Warden closes unfinished
work that's stopped or past its time limit, at whichever stage it stands, and it ends. Work under
way within its limit is refused.

Work here is `Watching`'s, with Watch and report's own stage joined. A close before Make ends the
work where it stands; one from Make on takes it to Watch and report, which ends it."""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import FROM_MAKE, Closed, Outcome, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import (
    WHO_CLOSED,
    CloseArrival,
    arrival,
    checker,
    close,
    token,
)
from tests.orchestrator.watch_and_report.conftest import Watching

__all__ = ["CloseArrival", "arrival", "checker", "close", "token"]

BEFORE_MAKE = [stage for stage in Stage if stage not in FROM_MAKE]
PAST = timedelta(hours=1, seconds=1)


def stop_where_it_stands(flow, stage):
    flow.record.add(
        Stopped(work=flow.work, stage=stage, round=1, by=flow.instance, at=flow.now, reason="x")
    )
    assert flow.step().kind is StepKind.STOPPED


def go_past_the_limit(flow, _stage):
    flow.now += PAST


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def closes(flow, close, arrival):
    return close(arrival(at=flow.now), record=flow.record)


@pytest.mark.parametrize("why", [stop_where_it_stands, go_past_the_limit])
@pytest.mark.parametrize("stage", Stage)
def test_rule_21_the_warden_closes_stopped_or_late_work_at_each_stage_and_it_ends(
    stage, why, close, arrival
):
    watching = Watching()
    flow = watching.run_to(stage)
    why(flow, stage)

    assert closes(flow, close, arrival) == STORED

    [entry] = flow.of(Closed)
    assert (entry.by, entry.stage, entry.round) == (WHO_CLOSED, stage, 1)
    # The last release can't read what a close before Make would say more.
    assert (entry.account is None) is (stage in BEFORE_MAKE)
    ended = watching.run()
    assert ended.kind is (StepKind.CLOSED if stage in BEFORE_MAKE else StepKind.FINISHED)
    assert place_of(flow).at_its_end
    assert flow.limits.past(place_of(flow), flow.now + PAST) is None


@pytest.mark.parametrize("stage", Stage)
def test_rule_21_work_under_way_within_its_limit_isnt_closed(stage, close, arrival):
    flow = Watching().run_to(stage)
    before = list(flow.record.kept)
    refused = closes(flow, close, arrival)
    assert (refused.taken, refused.refusal) == (Taken.REFUSED, Refusal.CANT_CLOSE)
    assert refused.reason.endswith(CantClose.DIDNT_COME_TO_THE_WARDEN.value)
    assert flow.record.kept == before


def test_rule_21_work_the_client_never_accepts_is_closed_at_verify(close, arrival):
    watching = Watching()
    flow = watching.run_to(Stage.VERIFY)
    assert flow.run().kind is StepKind.WAITING
    assert flow.lines()[-1] == (Stage.VERIFY, 1, Outcome.DONE)
    flow.now += PAST

    assert closes(flow, close, arrival) == STORED

    assert watching.run().kind is StepKind.FINISHED
    [entry] = flow.of(Closed)
    assert entry.stage is Stage.VERIFY
    # Verify keeps its one line, and Release says why it did nothing.
    assert [line[2] for line in flow.lines() if line[0] is Stage.VERIFY] == [Outcome.DONE]
    assert (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED) in flow.lines()


@pytest.mark.parametrize("why", [stop_where_it_stands, go_past_the_limit])
@pytest.mark.parametrize("stage", Stage)
def test_rule_21_a_close_sent_twice_adds_one_entry(stage, why, close, arrival):
    flow = Watching().run_to(stage)
    why(flow, stage)
    assert closes(flow, close, arrival) == STORED
    again = closes(flow, close, arrival)
    assert (again.taken, again.refusal) == (Taken.REFUSED, Refusal.CANT_CLOSE)
    assert again.reason.endswith(CantClose.CLOSED.value)
    assert len(flow.of(Closed)) == 1
