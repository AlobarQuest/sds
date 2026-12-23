"""The alarm raises held work as its own condition, keyed by the work, said from the record's
`Held` entry and never from the step."""

from sds.instance.alarm import STEP_CONDITIONS, Answer, Condition, condition_of
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.stages import Stage
from tests.instance.held.conftest import BEFORE, HELD, held


def test_a_held_step_is_an_alert_of_its_own_condition():
    assert Condition.HELD.value == "held"
    assert STEP_CONDITIONS[StepKind.CHANGE_HELD] is Condition.HELD
    assert Step(StepKind.CHANGE_HELD).alert
    assert condition_of(HELD) is Condition.HELD


def test_the_wardens_stop_isnt_the_held_condition():
    assert condition_of(Step(StepKind.HELD)) is None


def test_held_work_sends_one_firing_alert_keyed_by_the_work(alarm, record, hub, start):
    held(record, "work-a")
    [answer] = alarm.run(start, ["work-a"], {"work-a": HELD})
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.HELD)
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:held"
    assert sent["status"] == "firing"


def test_its_alert_says_the_entrys_words(alarm, record, hub, start):
    held(record, "work-a")
    alarm.run(start, ["work-a"], {"work-a": HELD})
    [sent] = hub.sent
    assert sent["title"] == "Work held at Watch and report: work-a"
    assert sent["message"] == (
        f"work-a is held at Watch and report: the change was rolled back, and the app runs the "
        f"commit before the merge, {BEFORE}, while the default branch follows it with a "
        "revert; the work is held until the Warden lifts the hold"
    )
    assert HELD.reason not in str(sent)


def test_a_held_step_the_record_doesnt_hold_gives_couldnt_check(alarm, record, hub, start):
    record.arrived("work-a", Stage.WATCH_AND_REPORT)
    [answer] = alarm.run(start, ["work-a"], {"work-a": HELD})
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: StepNotInRecordError"
    assert hub.sent == []
