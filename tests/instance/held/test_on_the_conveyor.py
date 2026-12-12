"""The alarm raises work that Watch and report held on the conveyor, from the step the conveyor
gave, on each pass, and raises it no more once the Warden lifts the hold."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.lift_the_hold import LiftArrival, lift_the_hold
from tests.instance.conftest import HELD_EVERY
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import FAILED, PASSED, REVERT_COMMIT

__all__ = ["checker", "token"]


@pytest.fixture
def watching():
    """Work Watch and report held on the conveyor, in round 1."""
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, REVERT_COMMIT], [PASSED, FAILED]
    watching.run_to_watch_and_report()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def test_the_alarm_raises_work_watch_and_report_held(watching, sender, setup, hub):
    flow = watching.flow
    alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)

    passes = [alarm.run(flow.now, [flow.work], {flow.work: flow.step()}) for _ in range(2)]

    assert passes[0] == passes[1]
    [answer] = passes[0]
    assert (answer.answer, answer.condition) == (Answer.ALERTED, Condition.HELD)
    assert [sent["key"] for sent in hub.sent] == [f"sds:work:{flow.work}:held"] * 2
    assert REVERT_COMMIT in hub.sent[0]["message"]


def test_after_the_lift_held_work_is_raised_no_more(watching, sender, setup, hub, checker, token):
    flow = watching.flow
    alarm = Alarm(flow.orchestrator, sender, setup, HELD_EVERY)
    lift_the_hold(
        flow.record, checker, LiftArrival(work=flow.work, token=token, at=flow.now, round=1)
    )
    later = flow.now + timedelta(seconds=HELD_EVERY)

    for _ in range(2):
        step = flow.step()
        assert step.kind is not StepKind.CHANGE_HELD
        answers = alarm.run(later, [flow.work], {flow.work: step})
        assert Condition.HELD not in [answer.condition for answer in answers]
    assert not [sent for sent in hub.sent if ":held" in sent["key"]]
