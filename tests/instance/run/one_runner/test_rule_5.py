"""Rule 5: acceptance gates Release, and the record's times show it, however long the pass that
released the work had already run when the client accepted it."""

import threading
from dataclasses import replace
from datetime import timedelta

from sds.instance.acting import Acting, RunnersRecord
from sds.instance.runner import Runner
from sds.orchestrator.entries import Accepted, Moved, Requested
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import Flow

MINUTE = timedelta(minutes=1)


class Held:
    def held(self):
        return True


class Alarmed:
    def run(self, now, works, steps):
        return ()


def test_rule_5_an_acceptance_during_a_long_pass_is_before_the_release_in_time_and_in_order(
    wired,
):
    """The client accepts while the pass is busy with another work, which it steps first."""
    flow = Flow()
    flow.work = "work-b"
    acting = Acting(Held())
    acting.begin(threading.Event())
    timed = RunnersRecord(flow.record, acting, lambda: flow.now)
    flow.run()
    assert flow.visits()[-1][0] is Stage.VERIFY
    began = flow.now

    flow.record.add(
        Requested(
            work="work-a",
            stage=Stage.INTAKE,
            round=1,
            by=flow.client,
            at=flow.now,
            text="Another change.",
            client="client-a",
            member="member-a",
        )
    )
    intake = flow.stages[Stage.INTAKE]
    ran = intake.script

    def the_client_accepts_meanwhile(given):
        flow.now += MINUTE
        flow.accept()
        flow.now += MINUTE
        return ran(given)

    intake.script = the_client_accepts_meanwhile
    orchestrator = replace(flow.orchestrator, record=timed, works=timed)
    parts = replace(wired, orchestrator=orchestrator, alarm=Alarmed(), reporters=(), works=timed)
    Runner(parts, lambda: flow.now).one_pass()

    entries = flow.record.entries("work-b")
    [accepted] = [entry for entry in entries if type(entry) is Accepted]
    [released] = [
        entry for entry in entries if type(entry) is Moved and entry.stage is Stage.RELEASE
    ]
    assert entries.index(accepted) < entries.index(released)
    assert began < accepted.at < released.at
