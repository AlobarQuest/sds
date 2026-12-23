"""Rule 21, for a long attempt: while it's under way, another work moves and an alarm is sent, and
the attempt never runs twice. A request to end the process is honored between works, and work that
was under way starts again cleanly."""

import threading
from dataclasses import replace

import pytest

from sds.instance.off_the_loop import Background, ReporterOffTheLoop
from sds.instance.runner import Runner
from sds.make.attempt import Ended
from sds.orchestrator.conveyor import Step, StepKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.instance.conftest import INSTANCE
from tests.instance.run.conftest import named
from tests.instance.run.long_work.conftest import ANOTHER
from tests.make.change.conftest import DONE, TEST, WRITE, Model


def test_rule_21_another_work_moves_and_an_alarm_is_sent_during_a_long_attempt(long_flow, hub):
    model = Model(WRITE, DONE)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()
    hub.sent.clear()

    flow.another_work_comes_in()
    flow.now += flow.limits.of(Stage.MAKE) * 2
    flow.runner.one_pass()

    assert model.sent == []
    assert flow.stages_reached(ANOTHER) == [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE]
    titles = [alert["title"] for alert in hub.sent]
    assert f"Work past its time limit at Make: {flow.work}" in titles
    assert any(ANOTHER in title for title in titles)


def test_rule_21_an_attempt_under_way_isnt_started_again_and_its_reply_is_taken_once_done(
    long_flow,
):
    model = Model(WRITE, DONE)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()
    flow.runner.one_pass()
    flow.runner.one_pass()
    assert len(flow.threads.started) == 1

    flow.finish_the_attempt()
    flow.passes_until_it_leaves_make()

    assert len(flow.threads.started) == 1
    assert len(model.sent) == 2
    assert flow.attempts_ended() == [Ended.DONE]
    assert len(flow.github.writes) == 1


@pytest.mark.parametrize("acts", ["write_files", "run_in_launch"])
def test_rule_21_a_process_that_ends_during_an_attempt_starts_again_cleanly(long_flow, acts):
    flow = long_flow(Model(WRITE, TEST, DONE, cost=2))
    setattr(flow.landlord, acts, flow.gate.holds(getattr(flow.landlord, acts)))
    flow.start_an_attempt()
    left_behind = flow.threads
    flow.threads = type(left_behind)()

    after = Model(WRITE, DONE)
    flow.start_the_process(after)
    flow.gate.opened.set()
    left_behind.join()
    flow.passes_until_it_leaves_make()

    # The first attempt is cut short and never sent again; the second, in a new launch, is whole.
    assert flow.attempts_ended() == [Ended.CUT_SHORT, Ended.DONE]
    assert flow.landlord.started == [1, 2]
    assert len(after.sent) == 2
    assert [write.launch for write in flow.github.writes] == ["launch-2"]


class EndsAfterTheFirst:
    """An orchestrator whose first step is `kind`, and comes with a request to end the process."""

    def __init__(self, record, ending, kind):
        self.record = record
        self.ending = ending
        self.kind = kind
        self.stepped = []

    def step(self, work, now):
        self.stepped.append(work)
        self.ending.set()
        return Step(self.kind)


class Alarmed:
    def __init__(self):
        self.works = []

    def run(self, now, works, steps):
        self.works += works
        return ()


@pytest.mark.parametrize(
    ("kind", "alarmed"), [(StepKind.MOVED, []), (StepKind.EXPIRED, ["work-a"])]
)
def test_rule_21_a_request_to_end_is_honored_between_works_and_no_alert_is_lost(
    wired, record, clock, kind, alarmed
):
    for work in ("work-a", "work-b"):
        record.add(Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    ending, alarm = threading.Event(), Alarmed()
    orchestrator = EndsAfterTheFirst(record, ending, kind)

    Runner(replace(wired, orchestrator=orchestrator, alarm=alarm, reporters=()), clock).run(ending)

    assert orchestrator.stepped == ["work-a"]
    assert alarm.works == alarmed


def test_rule_21_each_pass_starts_at_the_next_work_so_none_is_always_last(wired, record, clock):
    for work in ("work-a", "work-b", "work-c"):
        record.add(Moved(work=work, stage=Stage.INTAKE, round=1, by=INSTANCE, at=clock()))
    orchestrator = EndsAfterTheFirst(record, threading.Event(), StepKind.WAITING)
    runner = Runner(replace(wired, orchestrator=orchestrator, alarm=Alarmed(), reporters=()), clock)

    for _ in range(3):
        runner.one_pass()

    assert orchestrator.stepped[::3] == ["work-a", "work-b", "work-c"]
    assert sorted(orchestrator.stepped[:3]) == ["work-a", "work-b", "work-c"]


def test_rule_21_what_a_reporter_raised_is_alerted_under_the_stop(wired, clock, stop, hub):
    class Raising:
        def report(self, now):
            raise OSError("made-up")

    waiting = []
    off = ReporterOffTheLoop(Raising(), Background(start=waiting.append, grace=0))
    runner = Runner(replace(wired, reporters=named(off)), clock)
    runner.one_pass()
    waiting.pop()()
    stop.switch = Switch.STOPPED

    runner.one_pass()

    assert [alert["title"] for alert in hub.sent] == ["An instance's reporter raised"]
