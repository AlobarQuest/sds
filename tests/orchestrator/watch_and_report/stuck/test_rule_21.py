"""Rule 21 on the conveyor, for work stuck at Watch and report after its failed health check: the
Warden's close leaves it stuck no longer, so once any hold is lifted the stage runs as ended work,
the work ends, and a pass run again asks nothing and adds nothing. Stuck work that isn't closed is
still past its limit there. The Warden's retry of each way to stuck is taken and restarts the limit
from its time (D-135, D-146); a retry after a close or a stop is refused, and restarts nothing."""

from datetime import timedelta

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    BEFORE_THE_HOLD,
    WAYS,
    close,
    lift,
    stuck_on_the,
    wardens_retry,
)

LATER = timedelta(hours=2)


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    return place


def placed(watching):
    stations = (watching.github, watching.running, watching.healthy, watching.landlord)
    return [len(station.placed) for station in stations]


def past_the_limit(watching):
    return watching.arrival() + watching.flow.limits.of(Stage.WATCH_AND_REPORT) + LATER


def ended(way):
    """Work stuck the `way` named, closed, and, when it's held, its hold lifted."""
    watching, _ = stuck_on_the(way)
    assert close(watching) == STORED
    if way in AFTER_THE_HOLD:
        assert watching.flow.step().kind is StepKind.CHANGE_HELD
        lift(watching)
    return watching


@pytest.mark.parametrize("way", BEFORE_THE_HOLD)
def test_rule_21_one_pass_ends_closed_stuck_work(way):
    flow = ended(way).flow

    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.FINISHED
    assert place_of(flow).finished


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_a_pass_run_again_after_the_end_asks_nothing_and_adds_nothing(way):
    watching = ended(way)
    flow = watching.flow
    assert watching.run().kind is StepKind.FINISHED
    kept, asked = list(flow.record.kept), placed(watching)

    assert watching.run().kind is StepKind.FINISHED

    assert flow.record.kept == kept
    assert placed(watching) == asked


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_closed_stuck_work_that_ended_is_never_past_its_limit(way):
    watching = ended(way)
    assert watching.run().kind is StepKind.FINISHED

    assert (
        watching.flow.orchestrator.past_limit(watching.flow.work, past_the_limit(watching)) is None
    )


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_stuck_work_that_isnt_closed_is_past_its_limit_and_raised(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow

    step = flow.step()

    assert (step.kind, step.alert) == (StepKind.STUCK, True)
    past = flow.orchestrator.past_limit(flow.work, past_the_limit(watching))
    assert past is not None
    assert past.stage is Stage.WATCH_AND_REPORT


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_the_wardens_retry_of_stuck_work_restarts_the_limit_from_its_time(way):
    watching, name = stuck_on_the(way)
    flow = watching.flow

    assert wardens_retry(watching, later=LATER) == STORED

    [retried] = flow.of(Retried)
    assert (retried.stage, retried.call_name, retried.at) == (
        Stage.WATCH_AND_REPORT,
        name,
        flow.now + LATER,
    )
    assert place_of(flow).limit_counts_from == flow.now + LATER


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_a_retry_after_the_close_is_refused_and_restarts_nothing(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert close(watching) == STORED

    answer = wardens_retry(watching, later=LATER)

    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert flow.of(Retried) == []
    assert place_of(flow).limit_counts_from == watching.arrival()


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_a_retry_after_a_stop_is_refused_and_restarts_nothing(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="a stop",
        )
    )

    answer = wardens_retry(watching, later=LATER)

    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert place_of(flow).limit_counts_from == watching.arrival()
