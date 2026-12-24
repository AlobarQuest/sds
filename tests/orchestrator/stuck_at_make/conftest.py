"""Work that's stuck or waiting at Make (D-165), and the Warden's retry and close of it.

These tests don't run Make's stage, so the install's call and its reply are added here by hand, at
Make in the work's round. The reply's words are made up, and no test finds them in what the record
says. The retry and the close are sent with the flow's time limits, at the flow's time unless a test
gives another.
"""

from datetime import timedelta

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Called, Moved, Replied, Retried, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import checker, token

__all__ = ["checker", "token"]

INSTALL = "install"
REFUSAL = "words-from-the-install-refusal"
SECOND = timedelta(seconds=1)


def at_make(flow, **changes):
    round = flow.visits()[-1][1] if flow.visits() else 1
    values = {"work": flow.work, "stage": Stage.MAKE, "round": round, "at": flow.now}
    return values | changes


def add_reply(flow, call_name=INSTALL, words=REFUSAL):
    call = ModuleCall(name=call_name, ask="install the candidate's dependencies", module="module-1")
    place = at_make(flow)
    flow.record.add(Called(**place, by=flow.instance, call=call))
    reply = Reply(flow.module_actor, words)
    flow.record.add(Replied(**place, by=flow.module_actor, call_name=call_name, reply=reply))


def stuck_entry(flow, call_name=INSTALL, by=None, **changes):
    return Stuck(**at_make(flow, **changes), by=by or flow.instance, call_name=call_name)


def retried_entry(flow, call_name=INSTALL, by=None, **changes):
    return Retried(**at_make(flow, **changes), by=by or flow.warden, call_name=call_name)


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def arrived_at_make(flow):
    return flow.of(Moved)[-1].at


def past_the_limit(flow):
    """The first time past Make's limit, counted from the work's arrival there."""
    return arrived_at_make(flow) + flow.limits.of(Stage.MAKE) + SECOND


@pytest.fixture
def stuck(flow):
    """Take the flow's work to Make, add the install's call and its reply there, and add the stuck
    entry that names them, an hour after the work arrived."""

    def add(call_name=INSTALL, by=None):
        flow.run_to(Stage.MAKE)
        flow.now += timedelta(hours=1)
        add_reply(flow, call_name)
        entry = stuck_entry(flow, call_name, by=by)
        flow.record.add(entry)
        return entry

    return add


@pytest.fixture
def waiting(flow):
    """Take the flow's work to Make, add a call there and its reply, and set the flow's time past
    Make's limit: a reply that couldn't check after rule 21's tries leaves it so (D-145, D-165)."""

    def add(call_name=INSTALL):
        flow.run_to(Stage.MAKE)
        add_reply(flow, call_name)
        flow.now = past_the_limit(flow)
        return flow

    return add


@pytest.fixture
def retry(flow, checker, token):
    """Send the Warden's retry of the flow's work in its round, at the flow's time or the time
    given."""
    return lambda at=None: retry_the_work(
        flow.record,
        checker,
        RetryArrival(flow.work, token, at or flow.now, flow.visits()[-1][1]),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


@pytest.fixture
def close(flow, checker, token):
    """Send the Warden's close of the flow's work, at the flow's time or the time given."""
    return lambda at=None: close_the_work(
        flow.record, checker, CloseArrival(flow.work, token, at or flow.now), limits=flow.limits
    )
