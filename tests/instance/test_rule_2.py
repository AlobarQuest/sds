"""Rule 2, the alarm's part: work that waits for the client's approval at Decide is raised as an
alert, said from the work and the stage alone."""

import pytest

from sds.instance.alarm import STEP_CONDITIONS, Answer, Condition, StepNotInRecordError
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Call, ModelCall, PersonCall
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Called
from sds.orchestrator.stages import Stage

INSTANCE = Actor(ActorKind.INSTANCE, "instance-a")
ASK = "a made-up ask the alert never names"
TO_THE_CLIENT = PersonCall(name="approval", ask=ASK, of=ActorKind.PERSON_AT_THE_CLIENT)
WAITS = Step(StepKind.WAITING, "approval has no reply yet", waits_for_the_client=True)


def called(record, start, call: Call = TO_THE_CLIENT):
    record.arrived("work-a", Stage.DECIDE)
    record.add(Called(work="work-a", stage=Stage.DECIDE, round=1, by=INSTANCE, at=start, call=call))


def test_rule_2_work_waiting_for_the_clients_approval_sends_one_firing_alert(
    alarm, record, hub, start
):
    called(record, start)
    [answer] = alarm.run(start, ["work-a"], {"work-a": WAITS})
    assert (answer.answer, answer.condition) == (
        Answer.ALERTED,
        Condition.WAITING_FOR_THE_CLIENT,
    )
    [sent] = hub.sent
    assert sent["key"] == "sds:work:work-a:waiting_for_the_client"
    assert sent["title"] == "Work waiting for the client's approval at Decide: work-a"
    assert sent["message"] == "work-a waits at Decide for the client's approval."
    assert ASK not in str(sent)
    assert WAITS.reason not in str(sent)


def test_rule_2_the_same_wait_twice_sends_the_same_alert(alarm, record, hub, start):
    called(record, start)
    alarm.run(start, ["work-a"], {"work-a": WAITS})
    alarm.run(start, ["work-a"], {"work-a": WAITS})
    assert hub.sent[0] == hub.sent[1]


def test_rule_2_a_wait_the_record_doesnt_hold_is_couldnt_check(alarm, record, hub, start):
    called(record, start, ModelCall(name="approval", ask=ASK))
    [answer] = alarm.run(start, ["work-a"], {"work-a": WAITS})
    assert answer.answer is Answer.COULDNT_CHECK
    assert StepNotInRecordError.__name__ in answer.reason
    assert hub.sent == []


def test_rule_2_only_a_wait_can_wait_for_the_client():
    with pytest.raises(ValueError, match="only a wait"):
        Step(StepKind.MOVED, waits_for_the_client=True)


def test_rule_2_the_existing_conditions_are_unchanged():
    assert {kind: condition.value for kind, condition in STEP_CONDITIONS.items()} == {
        StepKind.REFUSED: "refused",
        StepKind.STOPPED: "stopped",
        StepKind.CAME_TO_THE_WARDEN: "came to the Warden",
        StepKind.STUCK: "stuck",
        StepKind.CHANGE_HELD: "held",
        StepKind.EXPIRED: "expired unanswered",
    }
    assert Condition.PAST_LIMIT.value == "past its limit"
