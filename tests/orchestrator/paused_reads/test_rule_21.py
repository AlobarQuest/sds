"""Rule 21 for the pause before each read of the commit an app runs: a try has no reply until the
pause after it was first asked is over, so a brief outage can't spend every try at once."""

from datetime import UTC, datetime, timedelta

from sds.modules.running_commit.call import MODULE as RUNNING_COMMIT
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModuleCall, Reply
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.stages import Stage

START = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
PAUSE = 30
REPLY = Reply(by=Actor(ActorKind.MODULE, RUNNING_COMMIT), data="made-up reply")


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def later(self, seconds):
        self.now += timedelta(seconds=seconds)


class Station:
    def __init__(self):
        self.asked = []

    def call(self, asked, /):
        self.asked.append(asked)
        return REPLY


def _asked(name, work="work-a", round_=1):
    call = ModuleCall(name=name, ask="made-up ask", module=RUNNING_COMMIT)
    return Asked(work=work, stage=Stage.RELEASE, round=round_, call=call)


def test_rule_21_a_try_has_no_reply_until_its_pause_is_over():
    clock, station = Clock(), Station()
    paused = PausedReads(station, pause=PAUSE, clock=clock)
    asked = _asked("read")
    assert paused.call(asked) is None
    clock.later(PAUSE - 1)
    assert paused.call(asked) is None
    assert station.asked == []
    clock.later(1)
    assert paused.call(asked) is REPLY
    assert station.asked == [asked]


def test_rule_21_each_try_waits_its_own_pause():
    clock, station = Clock(), Station()
    paused = PausedReads(station, pause=PAUSE, clock=clock)
    assert paused.call(_asked("read")) is None
    clock.later(PAUSE)
    assert paused.call(_asked("read")) is REPLY
    assert paused.call(_asked("read, try 2")) is None
    clock.later(PAUSE)
    assert paused.call(_asked("read, try 2")) is REPLY
    assert [asked.call.name for asked in station.asked] == ["read", "read, try 2"]


def test_rule_21_the_same_name_in_another_work_or_round_waits_its_own_pause():
    clock, station = Clock(), Station()
    paused = PausedReads(station, pause=PAUSE, clock=clock)
    assert paused.call(_asked("read")) is None
    clock.later(PAUSE)
    assert paused.call(_asked("read", work="work-b")) is None
    assert paused.call(_asked("read", round_=2)) is None
    assert station.asked == []


def test_rule_21_a_try_asked_again_after_its_reply_waits_a_new_pause():
    clock, station = Clock(), Station()
    paused = PausedReads(station, pause=PAUSE, clock=clock)
    paused.call(_asked("read"))
    clock.later(PAUSE)
    assert paused.call(_asked("read")) is REPLY
    assert paused.call(_asked("read")) is None


def test_rule_21_a_pause_of_zero_reads_at_once():
    station = Station()
    paused = PausedReads(station, pause=0, clock=Clock())
    assert paused.call(_asked("read")) is REPLY
    assert len(station.asked) == 1


def test_rule_21_a_call_the_pause_doesnt_name_is_asked_at_once():
    clock, station = Clock(), Station()
    paused = PausedReads(
        station, pause=PAUSE, clock=clock, pausing=lambda asked: asked.call.name == "read"
    )
    assert paused.call(_asked("another read")) is REPLY
    assert paused.call(_asked("read")) is None
    assert [asked.call.name for asked in station.asked] == ["another read"]
