"""Rule 21, the alarm's part, for held work: it's raised on every pass, and past Watch and report's
limit too, under the same keys, and the alarm adds nothing to the record."""

from datetime import timedelta

from sds.instance.alarm import Answer, Condition
from tests.instance.held.conftest import HELD, held


def test_rule_21_held_work_is_raised_on_every_pass_the_same(alarm, record, hub, start):
    held(record, "work-a")
    kept = list(record.kept)
    first = alarm.run(start, ["work-a"], {"work-a": HELD})
    second = alarm.run(start + timedelta(minutes=5), ["work-a"], {"work-a": HELD})
    assert first == second
    assert [answer.condition for answer in first] == [Condition.HELD]
    assert hub.sent[0] == hub.sent[1]
    assert record.kept == kept


def test_rule_21_past_its_limit_it_is_also_raised_as_past_its_limit(alarm, record, hub, start):
    held(record, "work-a")
    [past, raised] = alarm.run(start + timedelta(days=30), ["work-a"], {"work-a": HELD})
    assert (past.condition, past.answer) == (Condition.PAST_LIMIT, Answer.ALERTED)
    assert (raised.condition, raised.answer) == (Condition.HELD, Answer.ALERTED)
    assert "Watch and report" in hub.sent[0]["title"]
