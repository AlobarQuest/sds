"""Rule 21, the alarm's part, for stuck work: it's raised past Release's limit too, and a pass run
again sends the same alerts under the same keys."""

from datetime import timedelta

from sds.instance.alarm import Answer, Condition
from tests.instance.stuck.conftest import STUCK, stuck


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
