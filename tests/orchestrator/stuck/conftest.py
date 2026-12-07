"""Work that's stuck at Release: GitHub refused the merge for its own reason (HQ decision D-127),
and the Warden's retry of it.

The merge module's call and its reply are added here by hand, so these tests don't need Release's
stage; Release on the conveyor is in `tests/release/stuck/`. The reply's words are made up, and no
test finds them in what the work's step or alarm says.
"""

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage

MERGE = "merge"
REFUSAL = "words-from-the-refusal"


@pytest.fixture
def stuck(flow):
    """Take the flow's work to Release, add the merge's call and its reply there, and add the stuck
    entry that names them."""

    def add(call_name=MERGE, by=None):
        flow.run_to(Stage.RELEASE)
        round = flow.visits()[-1][1]
        add_refusal(flow, call_name, round)
        entry = stuck_entry(flow, call_name, round=round, by=by)
        flow.record.add(entry)
        return entry

    return add


def add_refusal(flow, call_name=MERGE, round=1):
    call = ModuleCall(name=call_name, ask="merge the candidate", module="module-1")
    place = {"work": flow.work, "stage": Stage.RELEASE, "round": round, "at": flow.now}
    flow.record.add(Called(**place, by=flow.instance, call=call))
    reply = Reply(flow.module_actor, REFUSAL)
    flow.record.add(Replied(**place, by=flow.module_actor, call_name=call_name, reply=reply))


def stuck_entry(flow, call_name=MERGE, by=None, **changes):
    values = {"work": flow.work, "stage": Stage.RELEASE, "round": 1, "at": flow.now}
    return Stuck(**(values | changes), by=by or flow.instance, call_name=call_name)


def retried_entry(flow, call_name=MERGE, by=None, **changes):
    values = {"work": flow.work, "stage": Stage.RELEASE, "round": 1, "at": flow.now}
    return Retried(**(values | changes), by=by or flow.warden, call_name=call_name)
