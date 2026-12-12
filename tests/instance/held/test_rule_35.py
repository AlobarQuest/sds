"""Rule 35, the alarm's part, for held work: the Warden's stop holds acts, not alerts. With the
stop on, held work is still raised, and raised again after each period; the alarm never reads the
stop."""

from datetime import timedelta

import pytest

from sds.instance.alarm import Alarm, Answer, Condition
from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import Orchestrator
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage
from sds.orchestrator.stations import Stations
from sds.orchestrator.stop import Switch
from tests.instance.conftest import HELD_EVERY, INSTANCE, LIMIT, NeverAsked
from tests.instance.held.conftest import HELD, held


class StoppedEverywhere:
    """The Warden's stop, on at every stage. Counts each time it's read."""

    def __init__(self):
        self.read = 0

    def ask(self, stage):
        self.read += 1
        return Switch.STOPPED


@pytest.fixture
def stop():
    return StoppedEverywhere()


@pytest.fixture
def stopped_alarm(record, sender, setup, stop):
    orchestrator = Orchestrator(
        instance=INSTANCE,
        record=record,
        stages={},
        stations=Stations(person=NeverAsked(), model=None, modules={}),
        stop=stop,
        budget=Budget(attempts=1, cost=0),
        limits=TimeLimits({stage: LIMIT for stage in Stage}),
        size_limit=3,
        wait=0,
    )
    return Alarm(orchestrator, sender, setup, HELD_EVERY)


def test_rule_35_with_the_wardens_stop_on_held_work_is_still_raised_again(
    stopped_alarm, record, hub, stop, start
):
    held(record, "work-a")
    every = timedelta(seconds=HELD_EVERY)
    for n in (0, 1):
        *_, answer = stopped_alarm.run(start + every * n, ["work-a"], {"work-a": HELD})
        assert (answer.condition, answer.answer) == (Condition.HELD, Answer.ALERTED)
    held_keys = [sent["key"] for sent in hub.sent if ":held" in sent["key"]]
    assert held_keys == ["sds:work:work-a:held", "sds:work:work-a:held:r1"]
    assert stop.read == 0
