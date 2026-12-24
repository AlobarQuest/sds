"""Rule 21 and D-157 A on the conveyor: unknown-before work waits at Watch and report with no entry
of its own, and is alerted only past the limit. The Warden's retry restarts the limit from its time
(D-146). A step run again after the retry asks nothing twice, and a second retry of the same case is
refused or found already done. A retry after a close or a stop restarts nothing."""

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Retried, Stopped
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from sds.watch_and_report.health_after import HEALTH
from tests.orchestrator.close.conftest import KnowsOneToken, Spy
from tests.orchestrator.watch_and_report.stuck.conftest import TOKEN, close, wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import (
    SECOND,
    failing,
    past,
    place_of,
)


def refused(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{Refusal.CANT_RETRY.value}: {why.value}"


def retried():
    watching = failing()
    watching.flow.now = past(watching)
    assert wardens_retry(watching) == STORED
    return watching


def health_retry(watching, at):
    flow = watching.flow
    return Retried(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=flow.warden,
        at=at,
        call_name=HEALTH,
    )


def test_rule_21_unknown_before_work_waits_and_is_alerted_only_past_its_limit():
    watching = failing()
    orchestrator = watching.flow.orchestrator
    assert orchestrator.past_limit(watching.flow.work, past(watching) - SECOND) is None
    alerted = orchestrator.past_limit(watching.flow.work, past(watching))
    assert alerted is not None
    assert alerted.stage is Stage.WATCH_AND_REPORT


def test_rule_21_the_wardens_retry_restarts_the_limit_from_its_time():
    watching = retried()
    [retry] = watching.flow.of(Retried)
    assert retry.call_name == HEALTH
    assert place_of(watching).limit_counts_from == retry.at
    assert watching.flow.orchestrator.past_limit(watching.flow.work, watching.flow.now) is None


def test_rule_21_a_step_run_again_after_the_retry_asks_nothing_twice():
    watching = retried()
    flow = watching.flow
    watching.reads = []
    assert flow.step().kind is StepKind.RAN
    kept = list(flow.record.kept)

    steps = [flow.step() for _ in range(3)]

    assert all(step.kind is StepKind.WAITING for step in steps)
    assert flow.record.kept == kept
    assert len(watching.reads_asked()) == 2
    assert len(watching.healths_asked()) == 1


def test_rule_21_a_second_retry_within_the_restarted_limit_is_refused_and_adds_nothing():
    watching = retried()
    refused(wardens_retry(watching), CantRetry.NOT_STUCK_OR_WAITING)
    assert len(watching.flow.of(Retried)) == 1


def test_rule_21_a_second_retry_past_the_restarted_limit_is_refused_and_adds_nothing():
    watching = retried()
    flow = watching.flow
    watching.reads = []
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.WAITING

    flow.now += flow.limits.of(Stage.WATCH_AND_REPORT) + SECOND
    refused(wardens_retry(watching), CantRetry.NOT_STUCK_OR_WAITING)

    assert len(flow.of(Retried)) == 1
    assert len(watching.reads_asked()) == 2


def test_rule_21_a_second_retry_that_loses_the_race_to_the_first_is_found_already_done():
    watching = failing()
    flow = watching.flow
    flow.now = past(watching)
    first = health_retry(watching, flow.now)
    racing = Spy(flow.record, before_add=lambda: flow.record.add(first))
    arrived = RetryArrival(work=flow.work, token=TOKEN, at=flow.now, round=1)

    answer = retry_the_work(
        racing, KnowsOneToken(TOKEN), arrived, limits=flow.limits, draft_tries=flow.draft_tries
    )

    assert answer == STORED
    assert flow.of(Retried) == [first]


def test_rule_21_a_retry_after_the_wardens_close_restarts_nothing():
    watching = failing()
    flow = watching.flow
    flow.now = past(watching)
    assert close(watching) == STORED
    arrived = place_of(watching).limit_counts_from

    answer = wardens_retry(watching)

    refused(answer, CantRetry.CLOSED)
    flow.record.add(health_retry(watching, flow.now + SECOND))
    assert place_of(watching).limit_counts_from == arrived
    assert len(flow.of(Closed)) == 1


def test_rule_21_a_retry_after_a_stop_restarts_nothing():
    watching = failing()
    flow = watching.flow
    flow.now = past(watching)
    arrived = place_of(watching).limit_counts_from
    stop = Stopped(
        work=flow.work,
        stage=Stage.WATCH_AND_REPORT,
        round=1,
        by=flow.instance,
        at=flow.now,
        reason="a stop",
        number=1,
    )
    flow.record.add(stop)

    refused(wardens_retry(watching), CantRetry.STOPPED)
    flow.record.add(health_retry(watching, flow.now + SECOND))

    assert place_of(watching).limit_counts_from == arrived
