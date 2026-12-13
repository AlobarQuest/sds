"""The alarm raises a launch left at Make from the record, whatever the latest step and whether or
not the work is past its limit (D-165 A). Its key takes the round, so a pass run again sends the
same alert for one work, stage, and round, and each round with a launch left has its own. Its words
are SDS's own: the work, the stage, the round, and that the landlord's time limit removes the
launch."""

from dataclasses import replace

import pytest

from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import LaunchLeft, Moved, WhyLeft
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY, INSTANCE, START

WORK = "work-a"
KEY = f"sds:work:{WORK}:launch_left"


def left_at_make(record, round=1, why=WhyLeft.REFUSED):
    """Work that left a launch at Make in `round` and stands at Verify."""
    for stage in (Stage.MAKE, Stage.VERIFY):
        record.add(Moved(work=WORK, stage=stage, round=round, by=INSTANCE, at=START))
        if stage is Stage.MAKE:
            record.add(
                LaunchLeft(work=WORK, stage=Stage.MAKE, round=round, by=INSTANCE, at=START, why=why)
            )


@pytest.mark.parametrize(
    ("why", "because"),
    [
        (WhyLeft.REFUSED, "its removal was refused"),
        (WhyLeft.COULDNT_CHECK, "its removal couldn't be checked in any try"),
    ],
)
def test_a_launch_left_is_raised_from_the_record_while_the_work_is_at_verify(
    alarm, record, hub, why, because
):
    left_at_make(record, why=why)
    [answer] = alarm.run(START, [WORK], {WORK: Step(StepKind.RAN)})
    assert (answer.answer, answer.condition, answer.key) == (
        Answer.ALERTED,
        Condition.LAUNCH_LEFT,
        f"{KEY}:r1",
    )
    [sent] = hub.sent
    assert sent["title"] == f"Launch left at Make: {WORK}, round 1"
    assert sent["message"] == (
        f"{WORK} left a launch at Make, round 1, for the landlord's time limit, which removes it: "
        f"{because}."
    )


def test_a_launch_left_is_raised_with_no_step_and_before_any_limit(alarm, record, hub):
    left_at_make(record)
    [answer] = alarm.run(START, [WORK])
    assert answer.condition is Condition.LAUNCH_LEFT
    assert len(hub.sent) == 1


def test_two_passes_send_the_one_alert_for_one_work_stage_and_round(alarm, record, hub):
    left_at_make(record)
    passes = [alarm.run(START, [WORK]) for _ in range(2)]
    assert passes[0] == passes[1]
    assert hub.sent[0] == hub.sent[1]
    assert {sent["key"] for sent in hub.sent} == {f"{KEY}:r1"}


def test_each_round_with_a_launch_left_has_its_own_alert(alarm, record, hub):
    left_at_make(record)
    left_at_make(record, round=2, why=WhyLeft.COULDNT_CHECK)
    answers = alarm.run(START, [WORK])
    assert [answer.key for answer in answers] == [f"{KEY}:r1", f"{KEY}:r2"]
    assert [sent["title"] for sent in hub.sent] == [
        f"Launch left at Make: {WORK}, round 1",
        f"Launch left at Make: {WORK}, round 2",
    ]


def test_work_with_no_launch_left_raises_nothing(alarm, record, hub):
    for stage in (Stage.MAKE, Stage.VERIFY):
        record.add(Moved(work=WORK, stage=stage, round=1, by=INSTANCE, at=START))
    [answer] = alarm.run(START, [WORK], {WORK: Step(StepKind.RAN)})
    assert answer.answer is Answer.NOTHING_TO_RAISE
    assert hub.sent == []


class FailsOnItsSecondRead:
    """A record that gives the entries once, for the limit, and raises on the alarm's next read."""

    def __init__(self, record):
        self.record = record
        self.reads = 0

    def entries(self, work):
        self.reads += 1
        if self.reads > 1:
            raise OSError("the record went away")
        return self.record.entries(work)


def test_a_record_that_cant_be_read_for_launches_left_is_couldnt_check(
    orchestrator, sender, setup, record, hub
):
    left_at_make(record)
    failing = replace(orchestrator, record=FailsOnItsSecondRead(record))
    [answer] = Alarm(failing, sender, setup, HELD_EVERY).run(START, [WORK])
    assert answer.answer is Answer.COULDNT_CHECK
    assert answer.reason == "the work couldn't be checked: OSError"
    assert hub.sent == []
