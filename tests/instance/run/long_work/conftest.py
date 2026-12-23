"""A runner over Make for a change, with the real model loop off its loop and a gate that holds the
attempt wherever a test puts it: in a send, a write, or a command. `Gate.entered` is set when the
attempt gets there, and the attempt goes on once a test opens the gate. Nothing here sleeps, and
nothing reaches a network, Docker, or a model."""

import threading
from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.alarm import Alarm
from sds.instance.alert_keys import WorkAlerts
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.instance.runner import Runner
from sds.make.attempt import read_ended
from sds.make.model_loop import ModelLoop
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.entries import Called, Moved, Replied, Requested
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.instance.conftest import HELD_EVERY
from tests.make.change.conftest import ChangeFlow

ANOTHER = "work-2"


class Gate:
    def __init__(self):
        self.entered = threading.Event()
        self.opened = threading.Event()

    def holds(self, act):
        """`act`, held at the gate the first time it's called."""

        def held(*given, **named):
            self.entered.set()
            assert self.opened.wait(10), "no test opened the gate"
            return act(*given, **named)

        return held


class Threads:
    """Starts work on a thread, as the instance does, and lets a test wait for it."""

    def __init__(self):
        self.started = []

    def __call__(self, run):
        self.started.append(threading.Thread(target=run, daemon=True))
        self.started[-1].start()

    def join(self):
        for thread in self.started:
            thread.join(10)
            assert not thread.is_alive()


class LongFlow(ChangeFlow):
    """Work at Make with an approved change, whose model is `model`, and the runner that steps
    it."""

    def __init__(self, wired, model):
        super().__init__(model)
        self.wired = wired
        self.gate = Gate()
        self.threads = Threads()
        self.start_the_process(model)
        self.run_at_make(steps=0)

    def start_the_process(self, model):
        """What a start builds: a model loop and a background that hold nothing in memory."""
        loop = ModelLoop(
            self.model_actor,
            model,
            self.modules[SECRET_STORE],
            self.record,
            stop=self.stop,
            clock=lambda: self.now,
            sleep=lambda seconds: None,
        )
        self.model = StationOffTheLoop(loop, Background(start=self.threads))
        orchestrator = self.orchestrator
        self.runner = Runner(
            replace(
                self.wired,
                orchestrator=orchestrator,
                alarm=Alarm(orchestrator, self.wired.sender, WorkAlerts("instance-1"), HELD_EVERY),
                reporters=(),
                works=self.record,
                stop=self.stop,
            ),
            lambda: self.now,
        )

    def start_an_attempt(self):
        """One pass, after which the attempt is held at the gate."""
        self.runner.one_pass()
        assert self.gate.entered.wait(10)

    def finish_the_attempt(self):
        self.gate.opened.set()
        self.threads.join()

    def passes_until_it_leaves_make(self):
        for _ in range(20):
            self.runner.one_pass()
            self.threads.join()
            if self.place().stage is not Stage.MAKE:
                return
        raise AssertionError("the work never left Make")

    def another_work_comes_in(self):
        """Another request, which goes as far as Decide, where it waits for the client."""
        self.person.script = lambda placed: None
        asks = PersonCall(name="ask", ask="is it approved?", of=ActorKind.PERSON_AT_THE_CLIENT)
        self.stages[Stage.DECIDE].calls_then_done(asks)
        self.record.add(
            Requested(
                work=ANOTHER,
                stage=Stage.INTAKE,
                round=1,
                by=self.client,
                at=self.now,
                text="Another change.",
                client="client-a",
                member="member-a",
            )
        )

    def place(self):
        place = where_it_stands(self.work, self.record.entries(self.work))
        assert place is not None
        return place

    def stages_reached(self, work):
        return [entry.stage for entry in self.of(Moved) if entry.work == work]

    def attempts_asked(self):
        return [
            entry
            for entry in self.of(Called)
            if entry.work == self.work and self.stations_model(entry)
        ]

    def stations_model(self, called):
        return self.orchestrator.stations.taking(called.call, None) is self.model

    def attempts_ended(self):
        return [
            read_ended(entry.reply.data)
            for entry in self.of(Replied)
            if entry.by == self.model_actor
        ]


@pytest.fixture
def long_flow(wired):
    """Builds a `LongFlow`. Its gate is opened at the end, so no thread outlives the test."""
    flows = []

    def build(model):
        flows.append(LongFlow(wired, model))
        return flows[-1]

    yield build
    for flow in flows:
        flow.finish_the_attempt()
