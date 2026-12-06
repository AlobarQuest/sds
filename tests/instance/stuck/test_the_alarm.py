"""The alarm raises stuck work as its own condition, said from the record and never from the reply
that holds GitHub's words."""

from sds.instance.alarm import STEP_CONDITIONS, Answer, Condition, condition_of
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.stages import Stage
from tests.instance.stuck.conftest import REFUSAL, STUCK, stuck


def test_a_stuck_step_is_an_alert_of_its_own_condition():
    assert Condition.STUCK.value == "stuck"
    assert STEP_CONDITIONS[StepKind.STUCK] is Condition.STUCK
    assert Step(StepKind.STUCK).alert
    assert condition_of(STUCK) is Condition.STUCK


def test_stuck_work_sends_one_firing_alert(alarm, record, hub, start):
    stuck(record, "work-a")
    [answer] = alarm.run(start, ["work-a"], {"work-a": STUCK})
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.STUCK)
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:stuck"
    assert sent["status"] == "firing"


def test_its_alert_names_the_work_the_stage_and_the_call(alarm, record, hub, start):
    stuck(record, "work-a")
    alarm.run(start, ["work-a"], {"work-a": STUCK})
    [sent] = hub.sent
    assert sent["title"] == "Work stuck at Release: work-a"
    assert sent["message"] == (
        "work-a is stuck at Release: GitHub refused the merge at Release, and its reason is in "
        "the record, in the reply to the call merge"
    )


def test_its_alert_copies_none_of_the_replys_words_or_the_steps(alarm, record, hub, start):
    stuck(record, "work-a")
    alarm.run(start, ["work-a"], {"work-a": STUCK})
    assert REFUSAL not in str(hub.sent)
    assert STUCK.reason not in str(hub.sent)


def test_a_stuck_step_the_record_doesnt_hold_gives_couldnt_check(alarm, record, hub, start):
    record.arrived("work-a", Stage.RELEASE)
    [answer] = alarm.run(start, ["work-a"], {"work-a": STUCK})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: StepNotInRecordError"
    assert hub.sent == []
