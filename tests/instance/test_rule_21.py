"""Rule 21, the alarm's part: work past its limit, or refused or stopped, is raised as an alert,
and a pass can run again without harm.

Each work in a pass gives one answer for each condition it holds, and work that couldn't be checked
is never reported as having nothing to raise (build quality 2).
"""

from datetime import timedelta

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import CameToTheWarden, Cancelled, CaseForTheWarden
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from tests.instance.conftest import HELD_EVERY, START


def test_rule_21_work_past_its_limit_sends_one_firing_alert(alarm, record, hub, late):
    record.arrived("work-a")
    [answer] = alarm.run(late, ["work-a"])
    assert answer.answer is Answer.ALERTED
    assert answer.condition is Condition.PAST_LIMIT
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:past_limit"
    assert sent["status"] == "firing"
    assert sent["severity"] == "warning"


def test_rule_21_work_within_its_limit_sends_nothing(alarm, record, hub, start, limit):
    record.arrived("work-a")
    [answer] = alarm.run(start + limit, ["work-a"])
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert hub.sent == []


def test_rule_21_finished_work_long_past_its_limit_sends_nothing(alarm, record, hub, start):
    record.finished("work-a")
    [answer] = alarm.run(start + timedelta(days=30), ["work-a"])
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert hub.sent == []


def test_rule_21_a_stopped_step_sends_one_firing_alert(alarm, record, hub, start):
    record.stopped("work-a", "all 3 attempts failed")
    step = Step(StepKind.STOPPED, "all 3 attempts failed")
    [answer] = alarm.run(start, ["work-a"], {"work-a": step})
    assert answer.answer is Answer.ALERTED
    assert answer.condition is Condition.STOPPED
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:stopped"
    assert sent["status"] == "firing"
    assert "all 3 attempts failed" in sent["message"]


def test_rule_21_a_refused_step_sends_one_firing_alert(alarm, record, hub, start):
    record.arrived("work-a", Stage.VERIFY)
    step = Step(StepKind.REFUSED, "Verify isn't joined")
    [answer] = alarm.run(start, ["work-a"], {"work-a": step})
    assert answer.answer is Answer.ALERTED
    assert answer.condition is Condition.REFUSED
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:refused"
    assert "Verify" in sent["title"]


def test_rule_21_a_step_that_isnt_an_alert_sends_nothing(alarm, record, hub, start):
    record.arrived("work-a")
    step = Step(StepKind.WAITING, "the client hasn't answered")
    [answer] = alarm.run(start, ["work-a"], {"work-a": step})
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert hub.sent == []


def test_rule_21_stopped_work_past_its_limit_gives_an_answer_for_each_condition(
    alarm, record, hub, late
):
    record.stopped("work-a", "all 3 attempts failed")
    step = Step(StepKind.STOPPED, "all 3 attempts failed")
    answers = alarm.run(late, ["work-a"], {"work-a": step})
    past, stopped = answers
    assert past.condition is Condition.PAST_LIMIT
    assert stopped.condition is Condition.STOPPED
    assert past.answer is Answer.ALERTED
    assert stopped.answer is Answer.ALERTED
    assert [sent["key"] for sent in hub.sent] == [
        "sds:work:work-a:past_limit",
        "sds:work:work-a:stopped",
    ]


def test_rule_21_running_a_pass_twice_sends_the_same_alerts(alarm, record, hub, late):
    record.arrived("work-a")
    record.stopped("work-b", "a model has used its cost of 100")
    steps = {"work-b": Step(StepKind.STOPPED, "a model has used its cost of 100")}
    first = alarm.run(late, ["work-a", "work-b"], steps)
    sent_first = list(hub.sent)
    second = alarm.run(late + timedelta(hours=5), ["work-a", "work-b"], steps)
    assert first == second
    assert hub.sent[len(sent_first) :] == sent_first


def test_rule_21_the_alarm_never_sends_resolved(alarm, record, hub, late):
    record.arrived("work-a")
    alarm.run(late, ["work-a"])
    record.finished("work-a", at=late)
    [answer] = alarm.run(late + timedelta(minutes=1), ["work-a"])
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert [sent["status"] for sent in hub.sent] == ["firing"]


def test_rule_21_a_record_that_raises_gives_couldnt_check_and_sends_nothing(
    alarm, record, hub, late
):
    record.arrived("work-a")
    record.raises = ConnectionError("the record's server went away")
    [answer] = alarm.run(late, ["work-a"], {"work-a": Step(StepKind.STOPPED, "stopped")})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: ConnectionError"
    assert hub.sent == []


def test_rule_21_work_that_hasnt_entered_the_flow_gives_couldnt_check(alarm, hub, late):
    [answer] = alarm.run(late, ["work-a"])
    assert answer.answer is Answer.COULDNT_CHECK
    assert hub.sent == []


def test_rule_21_one_work_that_couldnt_be_checked_leaves_the_others_alerted(
    alarm, record, hub, late
):
    record.arrived("work-b")
    first, second = alarm.run(late, ["work-a", "work-b"])
    assert first.work == "work-a"
    assert first.answer is Answer.COULDNT_CHECK
    assert second.work == "work-b"
    assert second.answer is Answer.ALERTED
    assert len(hub.sent) == 1


def test_rule_21_alert_hub_giving_no_answer_is_couldnt_send(alarm, record, hub, late):
    record.arrived("work-a")
    hub.raises = TimeoutError()
    [answer] = alarm.run(late, ["work-a"])
    assert answer.answer is Answer.COULDNT_SEND
    assert answer.reason.startswith("couldn't send: ")


def test_rule_21_alert_hub_failing_is_couldnt_send(alarm, record, hub, late):
    record.arrived("work-a")
    hub.reply = Reply(503, b"")
    [answer] = alarm.run(late, ["work-a"])
    assert answer.answer is Answer.COULDNT_SEND
    assert answer.reason == "couldn't send: alert-hub answered 503"


def test_rule_21_an_alert_the_sender_refuses_is_couldnt_send(orchestrator, sender, record, late):
    class CountingKey:
        def key(self, work, condition, count):
            return f"sds:{work}:2026"

        def severity(self, work, condition):
            return "warning"

    record.arrived("work-a")
    [answer] = Alarm(orchestrator, sender, CountingKey(), HELD_EVERY).run(late, ["work-a"])
    assert answer.answer is Answer.COULDNT_SEND
    assert answer.reason.startswith("refused: a key holds no time")


def test_rule_21_cancelled_work_long_past_its_limit_sends_nothing(alarm, record, hub, start):
    record.arrived("work-a", Stage.VERIFY)
    client = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
    record.add(Cancelled(work="work-a", stage=Stage.VERIFY, round=1, by=client, at=start))
    step = Step(StepKind.CANCELLED)
    [answer] = alarm.run(start + timedelta(days=30), ["work-a"], {"work-a": step})
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert hub.sent == []


MODEL = Actor(ActorKind.MODEL, "model-1")


def came_to_the_warden(record, work, case=CaseForTheWarden.TOO_BIG, at=START):
    record.arrived(work, Stage.PROPOSE, at)
    record.add(CameToTheWarden(work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=at, case=case))


CAME = Step(StepKind.CAME_TO_THE_WARDEN, "the request is too big, called by a model model-1")


def test_rule_21_work_that_came_to_the_warden_sends_one_firing_alert(alarm, record, hub, start):
    came_to_the_warden(record, "work-a")
    [answer] = alarm.run(start, ["work-a"], {"work-a": CAME})
    assert answer.answer is Answer.ALERTED
    assert answer.condition is Condition.CAME_TO_THE_WARDEN
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:came_to_the_warden"
    assert sent["status"] == "firing"


def test_rule_21_running_it_again_raises_the_same_key(alarm, record, hub, start):
    came_to_the_warden(record, "work-a")
    first = alarm.run(start, ["work-a"], {"work-a": CAME})
    second = alarm.run(start + timedelta(minutes=5), ["work-a"], {"work-a": CAME})
    assert first == second
    assert hub.sent[0] == hub.sent[1]


def test_rule_21_past_proposes_limit_it_is_also_raised_as_past_its_limit(alarm, record, hub, late):
    came_to_the_warden(record, "work-a")
    past, came = alarm.run(late, ["work-a"], {"work-a": CAME})
    assert (past.condition, past.answer) == (Condition.PAST_LIMIT, Answer.ALERTED)
    assert (came.condition, came.answer) == (Condition.CAME_TO_THE_WARDEN, Answer.ALERTED)
    assert "Propose" in hub.sent[0]["title"]


def test_rule_21_a_step_the_record_doesnt_hold_gives_couldnt_check(alarm, record, hub, start):
    record.arrived("work-a", Stage.PROPOSE)
    [answer] = alarm.run(start, ["work-a"], {"work-a": CAME})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: StepNotInRecordError"
    assert hub.sent == []


def test_rule_21_an_entry_the_record_cant_read_gives_couldnt_check(alarm, record, hub, late):
    """One kept at a stage other than Propose: the record can't read it back."""
    entry = CameToTheWarden(
        work="work-a",
        stage=Stage.PROPOSE,
        round=1,
        by=MODEL,
        at=START,
        case=CaseForTheWarden.TOO_BIG,
    )
    with pytest.raises(UnreadableEntryError) as unreadable:
        entry_of(row_of(entry) | {"stage": Stage.DECIDE.value, "number": 1})
    record.arrived("work-a", Stage.DECIDE)
    record.raises = unreadable.value
    [answer] = alarm.run(late, ["work-a"], {"work-a": CAME})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: UnreadableEntryError"
    assert hub.sent == []
