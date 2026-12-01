"""Rule 25, the alarm's part: the alarm acts only on the work its caller names.

The caller passes the work ids; the alarm lists no work, and sends nothing for work it wasn't given.
"""

import pytest

from sds.instance.alarm import Answer
from sds.orchestrator.conveyor import Step, StepKind


def test_rule_25_nothing_is_sent_for_work_the_pass_wasnt_given(alarm, record, hub, late):
    record.arrived("work-a")
    record.arrived("work-b")
    answers = alarm.run(late, ["work-a"])
    assert [answer.work for answer in answers] == ["work-a"]
    assert [sent["key"] for sent in hub.sent] == ["sds:work:work-a:past_limit"]


def test_rule_25_a_step_for_work_the_pass_wasnt_given_refuses_the_pass(alarm, record, hub, late):
    record.arrived("work-a")
    record.stopped("work-b", "stopped")
    with pytest.raises(ValueError, match="work-b"):
        alarm.run(late, ["work-a"], {"work-b": Step(StepKind.STOPPED, "stopped")})
    assert hub.sent == []


def test_rule_25_work_named_twice_is_alerted_once(alarm, record, hub, late):
    record.arrived("work-a")
    answers = alarm.run(late, ["work-a", "work-a"])
    assert [(answer.work, answer.answer) for answer in answers] == [("work-a", Answer.ALERTED)]
    assert len(hub.sent) == 1


def test_rule_25_a_pass_given_no_work_sends_nothing(alarm, record, hub, late):
    record.arrived("work-a")
    assert alarm.run(late, []) == ()
    assert hub.sent == []
