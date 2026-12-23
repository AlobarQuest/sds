"""Two processes on one record. Each `Process` is what a start builds: its own lock connection to a
real PostgreSQL database, its own background, and its own runner, over one flow whose record is in
memory and whose model call a gate can hold. Nothing here sleeps, and nothing reaches a network
past the test's own database."""

import threading
from contextlib import ExitStack
from dataclasses import replace

import pytest
from sqlalchemy import text

from sds.instance.acting import Acting, RunnersRecord
from sds.instance.alarm import Alarm
from sds.instance.alert_keys import WorkAlerts
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.instance.one_runner import OneRunner
from sds.orchestrator.calls import ModelCall, Reply
from sds.orchestrator.entries import Requested
from sds.orchestrator.stages import Stage
from sds.record.engine import open_engine
from sds.record.runner_lock import RunnerLock
from tests.instance.conftest import HELD_EVERY
from tests.instance.run.long_work.conftest import Gate
from tests.orchestrator.conftest import Flow, ScriptedStation
from tests.record.conftest import database, server

__all__ = ["database", "server"]

COST = 7
LONGEST = 20


class Lock(RunnerLock):
    """The real lock, which tells a test when it was refused and when it was taken."""

    def __init__(self, engine):
        super().__init__(engine)
        self.refused = threading.Event()
        self.taken = threading.Event()

    def take(self):
        taken = super().take()
        (self.taken if taken else self.refused).set()
        return taken

    def process_id(self):
        assert self._connection is not None
        return self._connection.execute(text("SELECT pg_backend_pid()")).scalar_one()


class Process:
    def __init__(self, flow, wired, sender, database):
        self.engine = open_engine(database.address("running"))
        self.lock = Lock(self.engine)
        self.acting = Acting(self.lock)
        self.background = Background(grace=0.2)
        record = RunnersRecord(flow.record, self.acting, flow.clock)
        self.asked = []

        def answer(asked):
            self.acting.check()
            self.asked.append(asked)
            return flow.answers(asked)

        model = ScriptedStation(flow.model_actor)
        model.script = answer
        orchestrator = replace(
            flow.orchestrator,
            record=record,
            works=record,
            stations=replace(
                flow.orchestrator.stations, model=StationOffTheLoop(model, self.background)
            ),
        )
        self.wired = replace(
            wired,
            orchestrator=orchestrator,
            alarm=Alarm(orchestrator, wired.sender, WorkAlerts("instance-1"), HELD_EVERY),
            reporters=(),
            works=record,
            stop=flow.stop,
            every=0,
            background=self.background,
        )
        self.ending = threading.Event()
        self.raised = []
        self.runner = OneRunner(
            self.wired,
            flow.clock,
            lock=self.lock,
            acting=self.acting,
            engine=self.engine,
            sender=sender,
            poll=0.01,
        )
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            self.runner.run(self.ending)
        except Exception as error:
            self.raised.append(error)

    def start(self):
        self.thread.start()
        return self

    def ends(self):
        self.thread.join(LONGEST)
        assert not self.thread.is_alive()

    def close(self):
        self.ending.set()
        self.ends()
        self.lock.release()
        self.engine.dispose()


class SharedFlow(Flow):
    """Work whose Make asks a model once in each round. `gate` holds that answer while `held`."""

    def __init__(self):
        super().__init__()
        self.gate = Gate()
        self.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
        self.record.add(
            Requested(
                work=self.work,
                stage=Stage.INTAKE,
                round=1,
                by=self.client,
                at=self.now,
                text="A change.",
                client="client-a",
                member="member-a",
            )
        )
        self.answers = self.gate.holds(
            lambda asked: Reply(by=self.model_actor, data="made", cost=COST)
        )

    def clock(self):
        return self.now


@pytest.fixture
def shared():
    return SharedFlow()


@pytest.fixture
def process(shared, wired, sender, database):
    """Starts nothing: gives a `Process` on the shared record, and ends each one at the end."""
    with ExitStack() as stack:

        def build():
            made = Process(shared, wired, sender, database)
            stack.callback(made.close)
            return made

        yield build
        shared.gate.opened.set()
