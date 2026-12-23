"""Rule 21, the alarm's part, for stuck work: it's raised past Release's limit too, and a pass run
again sends the same alerts under the same keys. Work stuck at Watch and report after its failed
health check (D-158, D-162) is raised past that stage's limit too, until the Warden's close; once
the close has ended it, the alarm raises nothing for it, however late."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm, Answer, Condition
from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY
from tests.instance.stuck.conftest import STUCK, stuck
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    WAYS,
    close,
    lift,
    stuck_on_the,
)


def test_rule_21_past_releases_limit_it_is_also_raised_as_past_its_limit(alarm, record, hub, late):
    stuck(record, "work-a")
    past, raised = alarm.run(late, ["work-a"], {"work-a": STUCK})
    assert (past.condition, past.answer) == (Condition.PAST_LIMIT, Answer.ALERTED)
    assert (raised.condition, raised.answer) == (Condition.STUCK, Answer.ALERTED)
    assert "Release" in hub.sent[0]["title"]


def test_rule_21_long_past_its_limit_it_is_still_raised(alarm, record, late):
    stuck(record, "work-a")
    [past, _] = alarm.run(late + timedelta(days=30), ["work-a"], {"work-a": STUCK})
    assert past.condition is Condition.PAST_LIMIT


def test_rule_21_running_it_again_sends_the_same_alerts(alarm, record, hub, start):
    stuck(record, "work-a")
    first = alarm.run(start, ["work-a"], {"work-a": STUCK})
    second = alarm.run(start + timedelta(minutes=5), ["work-a"], {"work-a": STUCK})
    assert first == second
    assert hub.sent[0] == hub.sent[1]
    assert len(record.kept) == 4


def late_at_watch(watching):
    return watching.arrival() + watching.flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(days=1)


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_stuck_work_at_watch_and_report_is_raised_past_its_limit(way, sender, setup, hub):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    step = flow.step()
    alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)

    answers = alarm.run(late_at_watch(watching), [flow.work], {flow.work: step})

    assert [(answer.condition, answer.answer) for answer in answers] == [
        (Condition.PAST_LIMIT, Answer.ALERTED),
        (Condition.STUCK, Answer.ALERTED),
    ]
    assert len(hub.sent) == 2


@pytest.mark.parametrize("way", WAYS)
def test_rule_21_the_alarm_raises_nothing_for_closed_stuck_work_once_it_ended(
    way, sender, setup, hub
):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert close(watching) == STORED
    if way in AFTER_THE_HOLD:
        lift(watching)
    step = watching.run()
    assert step.kind is StepKind.FINISHED
    alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)

    answers = alarm.run(late_at_watch(watching), [flow.work], {flow.work: step})

    assert [answer.answer for answer in answers] == [Answer.NOTHING_TO_RAISE]
    assert hub.sent == []
