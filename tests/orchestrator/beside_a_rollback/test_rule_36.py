"""Rule 36: a rolled-back change is held until the Warden lifts the hold, and a close or a cancel
isn't a lift (D-156). While the default branch still holds the failed release, the member's next
release would put the held change live, so the member's other work waits until the lift, however the
held work ended. In each state where it waits so, the Warden can lift the hold, and the lift ends
the wait. The client's page says which version runs for as long as the wait lasts."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.reading.merged_not_deployed.conftest import place_in_the_reply
from tests.watch_and_report.conftest import BASE

# The rolled-back work's state, from its hold with the default branch behind.
ENDED = {
    "closed": lambda beside: [beside.held().close()],
    "cancelled": lambda beside: [beside.held().cancel()],
    "stuck, then closed": lambda beside: [beside.stuck().close()],
    "stuck, then cancelled": lambda beside: [beside.stuck().cancel()],
    "stopped, then closed": lambda beside: [beside.held().stopped().close()],
    "cancelled, then stopped": lambda beside: [beside.held().cancel(), beside.stopped() and STORED],
    "cancelled, stopped, then closed": lambda beside: [
        beside.held().cancel(),
        beside.stopped().close(),
    ],
}


def shown(beside):
    """The commit the client's page is given as the one that runs while the branch is behind."""
    entries = beside.flow.record.entries(beside.flow.work)
    return place_in_the_reply(entries)["runs_while_the_branch_catches_up"]


@pytest.fixture(params=ENDED.values(), ids=ENDED.keys())
def ended(beside, request):
    beside.other()
    assert set(request.param(beside)) == {STORED}
    return beside


def test_rule_36_other_work_waits_after_a_close_or_a_cancel_with_the_branch_behind(ended):
    assert ended.waits()
    assert shown(ended) == BASE
    ended.watching.flow.now += ended.flow.limits.of(Stage.WATCH_AND_REPORT) * 10
    assert ended.waits()


def test_rule_36_the_lift_can_be_made_on_ended_work_and_ends_the_wait(ended):
    assert ended.lift() == STORED
    assert not ended.waits()
    assert shown(ended) is None


def test_rule_36_work_closed_once_the_branch_holds_the_revert_makes_nothing_wait(beside):
    beside.other()
    beside.held().held()
    assert beside.close() == STORED
    assert not beside.waits()


def test_rule_36_the_revert_ends_the_wait_on_cancelled_work(beside):
    beside.other()
    assert beside.held().cancel() == STORED
    assert beside.waits()
    beside.watching.run()
    assert not beside.waits()
