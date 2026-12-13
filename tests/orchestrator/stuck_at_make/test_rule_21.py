"""Rule 21, for work stuck or waiting at Make (D-165): a new stuck entry is raised by the alarm at
once (D-135); the Warden's retry that names it restarts Make's time limit from the retry's time, and
so does a retry of waiting work (D-146); a retry with no effect, after the Warden's close, restarts
nothing."""

from datetime import timedelta

from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Alarm, Answer, Condition
from sds.intake.answers import STORED
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Retried
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY, HOST, MADE_UP_TOKEN, MadeUpAlertHub, Setup
from tests.orchestrator.stuck_at_make.conftest import (
    INSTALL,
    REFUSAL,
    SECOND,
    arrived_at_make,
    at_make,
    place_of,
    retried_entry,
)


def limit_counts_from(flow):
    return place_of(flow).limit_counts_from


def limit(flow):
    return flow.limits.of(Stage.MAKE)


def test_rule_21_a_new_stuck_entry_at_make_is_raised_by_the_alarm_at_once(flow, stuck):
    stuck()
    assert flow.orchestrator.past_limit(flow.work, flow.now) is None
    step = flow.step()
    assert (step.kind, step.alert) == (StepKind.STUCK, True)
    hub = MadeUpAlertHub()
    sender = AlertSender(
        HOST, SecretValue(MADE_UP_TOKEN), Outbound(hub, sleep=lambda _: None), timeout=5.0
    )
    alarm = Alarm(flow.orchestrator, sender, Setup(), HELD_EVERY)
    [answer] = alarm.run(flow.now, [flow.work], {flow.work: step})
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.STUCK)
    [sent] = hub.sent
    assert sent["title"] == f"Work stuck at Make: {flow.work}"
    assert REFUSAL not in str(sent)


def test_rule_21_the_stuck_work_counts_from_its_arrival(flow, stuck):
    stuck()
    assert limit_counts_from(flow) == arrived_at_make(flow)


def test_rule_21_the_wardens_retry_of_stuck_work_restarts_the_limit_from_its_time(
    flow, stuck, retry
):
    stuck()
    flow.now += timedelta(hours=2)
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.MAKE, INSTALL)
    assert limit_counts_from(flow) == flow.now > arrived_at_make(flow)
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit(flow)) is None
    late = flow.orchestrator.past_limit(flow.work, flow.now + limit(flow) + SECOND)
    assert late is not None
    assert (late.stage, late.since) == (Stage.MAKE, flow.now)


def test_rule_21_the_wardens_retry_of_waiting_work_restarts_the_limit_from_its_time(
    flow, waiting, retry
):
    waiting()
    assert flow.orchestrator.past_limit(flow.work, flow.now) is not None
    assert retry() == STORED
    [entry] = flow.of(Retried)
    assert (entry.stage, entry.call_name) == (Stage.MAKE, INSTALL)
    assert limit_counts_from(flow) == flow.now
    assert flow.orchestrator.past_limit(flow.work, flow.now + limit(flow)) is None
    late = flow.orchestrator.past_limit(flow.work, flow.now + limit(flow) + SECOND)
    assert late is not None
    assert (late.stage, late.since) == (Stage.MAKE, flow.now)


def test_rule_21_a_retry_after_the_wardens_close_restarts_nothing(flow, stuck):
    stuck()
    flow.record.add(Closed(**at_make(flow), by=flow.warden, account="what Make had made"))
    flow.now += timedelta(hours=2)
    flow.record.add(retried_entry(flow))
    assert limit_counts_from(flow) == arrived_at_make(flow)
