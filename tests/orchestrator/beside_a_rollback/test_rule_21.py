"""Rule 21: work that waits at Release beside a rollback is raised past Release's time limit, and
the alert says why it waits and what ends the wait."""

from datetime import timedelta

from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.instance.alarm import Alarm, Answer, Condition
from sds.intake.answers import STORED
from sds.modules.alert_hub.sender import AlertSender
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY, HOST, MADE_UP_TOKEN, MadeUpAlertHub, Setup
from tests.orchestrator.beside_a_rollback.conftest import OTHER_WORK


def test_rule_21_the_alert_past_releases_limit_says_the_lift_ends_the_wait(beside):
    flow = beside.flow
    beside.other()
    assert beside.held().close() == STORED
    flow.now += flow.limits.of(Stage.RELEASE) + timedelta(minutes=1)
    hub = MadeUpAlertHub()
    sender = AlertSender(
        HOST, SecretValue(MADE_UP_TOKEN), Outbound(hub, sleep=lambda _: None), timeout=5.0
    )
    alarm = Alarm(flow.orchestrator, sender, Setup(), HELD_EVERY)

    [answer] = alarm.run(flow.now, [OTHER_WORK], {OTHER_WORK: beside.step_of()})

    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.PAST_LIMIT)
    [sent] = hub.sent
    assert sent["message"].endswith(
        f" Now, the work waits at Release while {flow.work}, of its member, is rolled back: the "
        f"wait ends once the Warden lifts the hold on {flow.work}."
    )
