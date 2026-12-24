"""Rule 21: work never waits silently, however a pass comes to skip the finished works. An alert
about one is still sent, one that isn't open any more is still closed, a work that can't be read is
raised in every pass, and a reply that comes late is still kept."""

import threading
from dataclasses import replace

import pytest

from sds.instance.alarm import Alarm
from sds.instance.alert_book import AlertBook
from sds.instance.alert_keys import WorkAlerts
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.instance.runner import Runner
from sds.orchestrator.calls import ModelCall, Reply
from sds.orchestrator.entries import Cancelled, LaunchLeft, Replied, Requested, WhyLeft
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY, INSTANCE, START
from tests.instance.run.long_work.conftest import Gate, Threads
from tests.orchestrator.conftest import Flow, ScriptedStation


def titles(hub):
    return [alert["title"] for alert in hub.sent if alert["status"] == "firing"]


def test_rule_21_a_launch_left_on_a_finished_work_is_raised_and_again_after_a_restart(
    restarted, finishes, hub, clock, reads
):
    left = LaunchLeft(
        work="done-a", stage=Stage.MAKE, round=1, by=INSTANCE, at=START, why=WhyLeft.REFUSED
    )
    finishes("done-a", left)
    title = "Launch left at Make: done-a, round 1"
    runner = restarted()
    runner.one_pass()
    assert titles(hub).count(title) == 1
    # It stays open, so it's sent again after the set time, with no read of the work.
    reads.clear()
    clock.later(6 * 60 * 60)
    runner.one_pass()
    assert titles(hub).count(title) == 2
    assert reads.count("done-a") == 0
    restarted().one_pass()
    assert titles(hub).count(title) == 3


def test_rule_21_the_alerts_of_a_work_that_ends_are_closed(
    runner, waits_at_decide, elsewhere, monkeypatch, reads, clock
):
    said = []
    now_open = AlertBook.now_open

    def spied(book, group, keys, *, whole, **others):
        said.append((group, tuple(keys), whole))
        return now_open(book, group, keys, whole=whole, **others)

    monkeypatch.setattr(AlertBook, "now_open", spied)
    waits_at_decide("open-a")
    runner.one_pass()
    assert [keys for group, keys, _ in said if group == ("said", "open-a")][-1] != ()

    said.clear()
    elsewhere.add(
        Cancelled(
            work="open-a",
            stage=Stage.DECIDE,
            round=1,
            by=Flow.client,
            at=clock(),
        )
    )
    runner.one_pass()
    for group in ("said", "stands"):
        assert ((group, "open-a"), (), True) in said

    # Once they're closed, no pass looks at the work again.
    said.clear()
    reads.clear()
    runner.one_pass()
    assert "open-a" not in reads
    assert not [group for group, _, _ in said if group == ("said", "open-a")]


def test_rule_21_a_finished_work_that_cant_be_read_is_raised_in_every_pass(
    runner, record, finishes, fresh, insert, reads
):
    finishes("done-a")
    finishes("done-b")
    with fresh.engine("owner").begin() as connection:
        insert(connection, "done-a", kind="NotAKind")
    raised = []
    alert = runner._alert
    runner._alert = lambda key, kind, message: raised.append(message) or alert(key, kind, message)
    for _ in range(3):
        raised.clear()
        reads.clear()
        runner.one_pass()
        assert any(message.startswith("A step of done-a raised") for message in raised)
        assert any(message.startswith("The record of done-a couldn't") for message in raised)
        assert "done-a" in reads
    assert "done-b" not in reads


class Drafting(Flow):
    """Work whose Propose asks a model, which a gate holds, and the runner that steps it."""

    def __init__(self, wired):
        super().__init__()
        self.gate, self.threads = Gate(), Threads()
        self.stages[Stage.PROPOSE].calls_then_done(ModelCall(name="draft", ask="?"))
        self.record.add(
            Requested(
                work=self.work,
                stage=Stage.INTAKE,
                round=1,
                by=self.client,
                at=self.now,
                text="A change.",
                client="client-1",
                member="member-1",
            )
        )
        station = ScriptedStation(self.model_actor)
        station.script = self.gate.holds(
            lambda asked: Reply(by=self.model_actor, data="a draft", cost=1)
        )
        flow = self.orchestrator
        orchestrator = replace(
            flow,
            stations=replace(
                flow.stations, model=StationOffTheLoop(station, Background(start=self.threads))
            ),
        )
        self.runner = Runner(
            replace(
                wired,
                orchestrator=orchestrator,
                alarm=Alarm(orchestrator, wired.sender, WorkAlerts("instance-1"), HELD_EVERY),
                reporters=(),
                works=self.record,
            ),
            lambda: self.now,
        )

    def replies(self):
        return [entry for entry in self.record.kept if isinstance(entry, Replied)]


@pytest.mark.parametrize("passes_before_it_comes", [1, 3])
def test_rule_21_a_reply_that_comes_after_the_work_ended_is_kept(wired, passes_before_it_comes):
    flow = Drafting(wired)
    flow.runner.one_pass()
    assert flow.gate.entered.wait(10)
    flow.record.add(
        Cancelled(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.client,
            at=flow.now,
        )
    )
    for _ in range(passes_before_it_comes):
        flow.runner.one_pass()
    assert flow.replies() == []

    flow.gate.opened.set()
    flow.threads.join()
    flow.runner.one_pass()
    assert len(flow.replies()) == 1


def test_rule_21_a_runner_that_ends_keeps_the_reply_to_a_work_that_ended(wired):
    flow = Drafting(wired)
    flow.runner.one_pass()
    assert flow.gate.entered.wait(10)
    flow.record.add(
        Cancelled(
            work=flow.work,
            stage=Stage.PROPOSE,
            round=1,
            by=flow.client,
            at=flow.now,
        )
    )
    flow.runner.one_pass()
    flow.gate.opened.set()
    flow.threads.join()
    ended = threading.Event()
    ended.set()
    flow.runner.run(ended)
    flow.runner.finish()
    assert len(flow.replies()) == 1
