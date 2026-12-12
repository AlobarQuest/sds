"""The alarm raises work that Release gave out as stuck on the conveyor, from the step the conveyor
gave, with none of GitHub's words."""

from sds.instance.alarm import Alarm, Answer, Condition
from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from tests.instance.conftest import HELD_EVERY
from tests.release.conftest import ANSWERS, MARKER, WORK, Releasing, reading_flow


def test_the_alarm_raises_work_release_gave_out_as_stuck(sender, setup, hub):
    releasing = Releasing(reading_flow())
    releasing.answer = ANSWERS[f"refused: {Why.GITHUB.name}"]
    flow = releasing.to_the_reply()
    step = flow.step()
    assert step.kind is StepKind.STUCK
    alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)
    [answer] = alarm.run(flow.now, [WORK], {WORK: step})
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.STUCK)
    [sent] = hub.sent
    assert sent["key"] == f"sds:work:{WORK}:stuck"
    assert MARKER not in str(sent)
