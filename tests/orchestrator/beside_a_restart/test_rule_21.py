"""Rule 21, for work that waits at Release beside a restart: the wait is under Release's time
limit, and past it the alarm raises the work."""

from datetime import timedelta

from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Alarm, Answer, Condition
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY, HOST, MADE_UP_TOKEN, MadeUpAlertHub, Setup
from tests.orchestrator.beside_a_restart.conftest import (
    APP_DOWN,
    DEPLOY,
    DEPLOY_WORK,
    RESTART_WORK,
)


def test_rule_21_a_restart_waiting_beside_a_deploy_is_raised_past_releases_limit(flow):
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)
    flow.now += timedelta(minutes=2)
    flow.asks(DEPLOY_WORK)
    flow.now -= timedelta(minutes=2)
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    hub = MadeUpAlertHub()
    sender = AlertSender(
        HOST, SecretValue(MADE_UP_TOKEN), Outbound(hub, sleep=lambda _: None), timeout=5.0
    )
    alarm = Alarm(flow.orchestrator, sender, Setup(), HELD_EVERY)

    step = flow.step_of(RESTART_WORK)
    [within] = alarm.run(flow.now, [RESTART_WORK], {RESTART_WORK: step})
    flow.now += flow.limits.of(Stage.RELEASE) + timedelta(minutes=1)
    step = flow.step_of(RESTART_WORK)
    [past] = alarm.run(flow.now, [RESTART_WORK], {RESTART_WORK: step})

    assert step.kind is StepKind.WAITING
    assert within.answer is Answer.NOTHING_TO_RAISE
    assert (past.answer, past.condition) == (Answer.ALERTED, Condition.PAST_LIMIT)
