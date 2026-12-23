"""Rule 21 for a read that waits past Watch and report's time limit: it goes on at the slower
interval, across a restart, and the right answer still finishes the work. The Warden's alert for the
work is one alert, from the first pass past the limit. The Warden's retry reads at once."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm, Condition
from sds.instance.alert_keys import WorkAlerts
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Replied, Retried, Stuck
from sds.watch_and_report.app_back import ROLLBACK_READ, RUNNING
from tests.orchestrator.slower_reads.conftest import EVERY, LIMIT, PASS, Waiting
from tests.orchestrator.watch_and_report.conftest import COMMIT


def gaps(times):
    return [later - earlier for earlier, later in zip(times, times[1:], strict=False)]


def test_rule_21_past_the_limit_the_read_is_made_once_an_interval():
    waiting = Waiting().past_its_limit()
    steps = waiting.passes(timedelta(hours=3))
    assert {step.kind for step in steps} == {StepKind.WAITING}
    assert len(waiting.read_at) == 12
    assert set(gaps(waiting.read_at)) == {EVERY}


@pytest.mark.parametrize("reports", [None, COMMIT], ids=["couldn't check", "the merged commit"])
def test_rule_21_the_merged_commit_finishes_the_work_however_long_it_took(reports):
    waiting = Waiting().past_its_limit()
    waiting.reports = reports
    waiting.passes(timedelta(hours=6))
    waiting.reports = COMMIT
    assert waiting.passes(EVERY)[-1].kind is StepKind.FINISHED


def test_rule_21_a_restart_never_reads_early():
    waiting = Waiting().past_its_limit()
    waiting.passes(timedelta(minutes=20))
    [read] = waiting.read_at
    for _ in range(12):
        waiting.restart()
        waiting.one_pass()
    assert waiting.read_at == [read]
    waiting.passes(EVERY)
    assert gaps(waiting.read_at) == [EVERY]


def test_rule_21_after_a_long_time_down_the_reads_go_on_at_the_interval():
    waiting = Waiting().past_its_limit()
    waiting.flow.now += timedelta(hours=10)
    waiting.restart()
    waiting.passes(timedelta(hours=1))
    assert len(waiting.read_at) == 4
    assert set(gaps(waiting.read_at)) == {EVERY}


def test_rule_21_the_wardens_alert_is_one_alert_from_the_first_pass_past_the_limit():
    waiting = Waiting()
    flow = waiting.flow
    raised = {}
    for _ in range(6 * LIMIT // timedelta(seconds=PASS)):
        step = waiting.one_pass()
        alarm = Alarm(flow.orchestrator, NoSender(), WorkAlerts("instance-1"), 3600)
        for one in alarm.raised(flow.work, flow.now, step):
            raised.setdefault(one, flow.now)
    [(alert, first)] = raised.items()
    assert alert.condition is Condition.PAST_LIMIT
    assert timedelta(0) < first - (waiting.arrival() + LIMIT) <= timedelta(seconds=PASS)


class NoSender:
    def send(self, alert):
        raise AssertionError("an alert was sent")


def goes_back_and_stays_on_the_failed_release():
    """Work whose rollback deployed, and whose app still reports the merged commit, stepped past the
    time limit."""
    waiting = Waiting(rolls_back=True)
    waiting.passes(timedelta(hours=2))
    return waiting


def test_rule_21_a_rollbacks_read_still_ends_at_the_limit_with_the_work_stuck():
    waiting = goes_back_and_stays_on_the_failed_release()
    [stuck] = waiting.flow.of(Stuck)
    assert stuck.call_name.startswith(ROLLBACK_READ)
    assert waiting.one_pass().kind is StepKind.STUCK


def test_rule_21_the_wardens_retry_reads_at_once():
    waiting = goes_back_and_stays_on_the_failed_release()
    flow = waiting.flow
    [stuck] = flow.of(Stuck)
    flow.record.add(
        Retried(
            work=flow.work,
            stage=stuck.stage,
            round=stuck.round,
            by=flow.warden,
            at=flow.now,
            call_name=stuck.call_name,
        )
    )
    waiting.read_at.clear()
    waiting.one_pass()
    assert waiting.read_at == [flow.now]
    assert any(entry.name.startswith(RUNNING) for entry in flow.of(Replied) if entry.at == flow.now)
