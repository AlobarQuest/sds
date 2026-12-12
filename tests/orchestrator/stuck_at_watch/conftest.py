"""Work that's stuck at Watch and report: the revert after a failed health check was refused, or
the default branch's head was no longer the merged commit (D-154 addition 2, D-158), and the
Warden's retry of it.

The revert's call and its reply are added here by hand, so these tests don't need Watch and
report's stage. The reply's words are made up, and no test finds them in what the record says.
"""

from datetime import timedelta

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Retried, Stopped, Stuck
from sds.orchestrator.stages import Stage

REVERT = "revert"
REFUSAL = "words-from-the-revert-refusal"


@pytest.fixture
def stuck(flow):
    """Take the flow's work to Watch and report, add the revert's call and its reply there, and add
    the stuck entry that names them, an hour after the work arrived."""

    def add(call_name=REVERT, by=None):
        flow.run_to(Stage.WATCH_AND_REPORT)
        flow.now += timedelta(hours=1)
        add_refusal(flow, call_name)
        entry = stuck_entry(flow, call_name, by=by)
        flow.record.add(entry)
        return entry

    return add


def at_watch(flow, **changes):
    round = flow.visits()[-1][1] if flow.visits() else 1
    values = {"work": flow.work, "stage": Stage.WATCH_AND_REPORT, "round": round, "at": flow.now}
    return values | changes


def add_refusal(flow, call_name=REVERT, words=REFUSAL):
    call = ModuleCall(name=call_name, ask="write the revert", module="module-1")
    place = at_watch(flow)
    flow.record.add(Called(**place, by=flow.instance, call=call))
    reply = Reply(flow.module_actor, words)
    flow.record.add(Replied(**place, by=flow.module_actor, call_name=call_name, reply=reply))


def stuck_entry(flow, call_name=REVERT, by=None, **changes):
    return Stuck(**at_watch(flow, **changes), by=by or flow.instance, call_name=call_name)


def retried_entry(flow, call_name=REVERT, by=None, **changes):
    return Retried(**at_watch(flow, **changes), by=by or flow.warden, call_name=call_name)


def stopped(flow, number=1):
    return Stopped(**at_watch(flow), by=flow.instance, reason="a stop", number=number)
