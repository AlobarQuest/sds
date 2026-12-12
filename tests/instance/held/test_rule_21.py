"""Rule 21, the alarm's part, for held work: it's raised on every pass, and past Watch and report's
limit too. Within one period of the setting, a pass sends the same alert; once each period passes,
counted from the round's `Held`, it's a new alert. The alarm adds nothing to the record. A hold with
nothing rolled back (D-154 addition 3) is raised and raised again the same way, with its own text:
that the app still runs the failed release."""

from datetime import timedelta

from sds.instance.alarm import Answer, Condition
from tests.instance.conftest import HELD_EVERY
from tests.instance.held.conftest import HELD, held

EVERY = timedelta(seconds=HELD_EVERY)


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


def held_alerts(hub):
    """The held alerts sent, without those for work past its limit."""
    return [sent for sent in hub.sent if sent["key"].startswith("sds:work:work-a:held")]


def held_keys(alarm, hub, at):
    """The held alert's key, after a pass at `at`."""
    alarm.run(at, ["work-a"], {"work-a": HELD})
    return held_alerts(hub)[-1]["key"]


def test_rule_21_within_one_period_the_held_alert_is_the_same(alarm, record, hub, start):
    held(record, "work-a")
    keys = {held_keys(alarm, hub, at) for at in (start, start + EVERY / 2)}
    keys.add(held_keys(alarm, hub, start + EVERY - timedelta(seconds=1)))
    assert keys == {"sds:work:work-a:held"}


def test_rule_21_after_each_period_the_held_alert_is_a_new_one(alarm, record, hub, start):
    held(record, "work-a")
    keys = [held_keys(alarm, hub, start + EVERY * n) for n in (0, 1, 2)]
    assert keys == ["sds:work:work-a:held", "sds:work:work-a:held:r1", "sds:work:work-a:held:r2"]


def test_rule_21_a_held_alert_raised_again_still_says_it_is_held(alarm, record, hub, start):
    held(record, "work-a")
    alarm.run(start, ["work-a"], {"work-a": HELD})
    alarm.run(start + EVERY, ["work-a"], {"work-a": HELD})
    first, again = held_alerts(hub)
    assert again["key"] != first["key"]
    assert (again["title"], again["message"]) == (first["title"], first["message"])
    assert again["title"] == "Work held at Watch and report: work-a"


def test_rule_21_a_pass_run_twice_in_one_period_sends_identical_alerts(alarm, record, hub, start):
    held(record, "work-a")
    at = start + EVERY * 3 + timedelta(minutes=1)
    assert alarm.run(at, ["work-a"], {"work-a": HELD}) == alarm.run(
        at, ["work-a"], {"work-a": HELD}
    )
    first, again = held_alerts(hub)
    assert first == again
    assert first["key"] == "sds:work:work-a:held:r3"


def test_rule_21_a_long_hold_is_still_raised_again(alarm, record, hub, start):
    held(record, "work-a")
    key = held_keys(alarm, hub, start + EVERY * 1001)
    assert key == "sds:work:work-a:held:r1001"
    assert [a.answer for a in alarm.run(start + EVERY * 1001, ["work-a"], {"work-a": HELD})] == [
        Answer.ALERTED,
        Answer.ALERTED,
    ]


def test_rule_21_a_later_rounds_hold_counts_from_its_own_held(alarm, record, hub, start):
    held(record, "work-a")
    second_hold = start + EVERY * 5
    held(record, "work-a", at=second_hold, round=2)
    assert held_keys(alarm, hub, second_hold) == "sds:work:work-a:held"
    assert held_keys(alarm, hub, second_hold + EVERY) == "sds:work:work-a:held:r1"


def test_rule_21_raising_held_work_again_adds_nothing_to_the_record(alarm, record, hub, start):
    held(record, "work-a")
    kept = list(record.kept)
    for n in range(3):
        alarm.run(start + EVERY * n, ["work-a"], {"work-a": HELD})
    assert record.kept == kept
    assert len(hub.sent) > 3


def test_rule_21_only_the_held_alert_is_raised_again(alarm, record, hub, start):
    held(record, "work-a")
    alarm.run(start + EVERY * 2, ["work-a"], {"work-a": HELD})
    assert [sent["key"] for sent in hub.sent] == [
        "sds:work:work-a:past_limit",
        "sds:work:work-a:held:r2",
    ]


def test_rule_21_a_hold_with_nothing_rolled_back_is_raised_and_raised_again(
    alarm, record, hub, start
):
    held(record, "work-a", commit=None)
    keys = [held_keys(alarm, hub, start + EVERY * n) for n in (0, 1)]
    first, again = held_alerts(hub)
    assert keys == ["sds:work:work-a:held", "sds:work:work-a:held:r1"]
    assert first["title"] == again["title"] == "Work held at Watch and report: work-a"
    assert first["message"] == again["message"]
    assert first["message"].startswith(
        "work-a is held at Watch and report: the app failed its health check after the release, "
        "and nothing was rolled back"
    )
    assert "still runs the failed release" in first["message"]
