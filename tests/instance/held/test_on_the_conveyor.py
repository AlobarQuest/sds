"""The alarm raises work that Watch and report held on the conveyor, from the step the conveyor
gave, on each pass."""

from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT


def test_the_alarm_raises_work_watch_and_report_held(sender, setup, hub):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, REVERT_COMMIT], [PASSED, FAILED]
    watching.run_to_watch_and_report()
    step = watching.run()
    assert step.kind is StepKind.CHANGE_HELD
    flow = watching.flow
    alarm = Alarm(flow.orchestrator, sender, setup)

    passes = [alarm.run(flow.now, [flow.work], {flow.work: flow.step()}) for _ in range(2)]

    assert passes[0] == passes[1]
    [answer] = passes[0]
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.HELD)
    assert [sent["key"] for sent in hub.sent] == [f"sds:work:{flow.work}:held"] * 2
    assert REVERT_COMMIT in hub.sent[0]["message"]
