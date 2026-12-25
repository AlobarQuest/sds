"""Who may retry a work, read from where it stands (D-127).

The Warden may retry work that SDS raised as stuck at Release, until the work is closed, cancelled,
stopped, or finished. Work that isn't stuck is refused, and so is each of those, by name, even with
a stuck entry standing.
"""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Cancelled, Outcome, StageLine, Stopped
from sds.orchestrator.place import Place
from sds.orchestrator.retrying import CantRetry, refusal_to_retry
from sds.orchestrator.stages import LAST, Stage
from sds.propose.draft_tries import MOST_TRIES
from tests.orchestrator.close.conftest import closed
from tests.orchestrator.stuck.conftest import stuck_entry


def stuck_at_release(flow, **changes):
    place = Place(
        work=flow.work,
        stage=Stage.RELEASE,
        round=1,
        arrived_at=flow.start,
        stuck=stuck_entry(flow),
    )
    return replace(place, **changes)


def cancel(flow):
    return Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)


def stop(flow):
    return Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )


def test_stuck_work_may_be_retried(flow):
    assert refusal_to_retry(stuck_at_release(flow), None, (), MOST_TRIES) is None


def test_closed_work_with_a_stuck_entry_standing_is_refused_as_closed(flow):
    place = stuck_at_release(flow, closed=closed(flow, stage=Stage.RELEASE))
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.CLOSED


def test_cancelled_work_with_a_stuck_entry_standing_is_refused_as_cancelled(flow):
    assert (
        refusal_to_retry(stuck_at_release(flow, cancelled=cancel(flow)), None, (), MOST_TRIES)
        is CantRetry.CANCELLED
    )


def test_stopped_stuck_work_is_refused_as_not_built_yet(flow):
    why = refusal_to_retry(stuck_at_release(flow, stopped=stop(flow)), None, (), MOST_TRIES)
    assert why is CantRetry.STOPPED
    assert why.value == "retrying stopped work isn't built yet"


def test_finished_work_is_refused_as_finished(flow):
    line = StageLine(
        work=flow.work,
        stage=LAST,
        round=1,
        by=flow.instance,
        at=flow.now,
        outcome=Outcome.DONE,
        line="done",
    )
    place = stuck_at_release(flow, stage=LAST, stuck=None, line=line)
    assert place.finished
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.FINISHED


@pytest.mark.parametrize("stage", list(Stage))
def test_work_that_isnt_stuck_is_refused_as_not_stuck(flow, stage):
    assert refusal_to_retry(
        stuck_at_release(flow, stage=stage, stuck=None), None, (), MOST_TRIES
    ) is (CantRetry.NOT_STUCK_OR_WAITING)


def test_a_closed_and_cancelled_place_names_the_close_first(flow):
    place = stuck_at_release(flow, closed=closed(flow, stage=Stage.RELEASE), cancelled=cancel(flow))
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.CLOSED


def test_a_cancelled_and_stopped_place_names_the_cancel_first(flow):
    """The stop is one no retry can name there: the second at its place."""
    second = replace(stop(flow), number=2)
    place = stuck_at_release(flow, cancelled=cancel(flow), stopped=second)
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.CANCELLED


def test_each_refusal_says_its_own_text():
    assert {why.name: why.value for why in CantRetry} == {
        "CLOSED": "the work is already closed",
        "CANCELLED": "the client cancelled the work",
        "STOPPED": "retrying stopped work isn't built yet",
        "FINISHED": "the work is finished",
        "TRIES_LEFT": "the request's draft has tries left, so SDS asks for it again",
        "A_REPLY_IS_KEPT": "a model's reply to the request is already kept",
        "NOT_STUCK_OR_WAITING": (
            "the work isn't stuck at Make, Release, or Watch and report, or waiting at Make, "
            "Verify, or Release past its time limit, or at Propose past its time limit with every "
            "try of its draft used, or waiting at Watch and report past its time limit on a failed "
            "health check SDS couldn't say was failing before the merge, for a candidate with no "
            "statement"
        ),
        "A_CALL_IS_OUT": "a call is still out; the conveyor asks it again",
        "NOTHING_REPLIED": "nothing has replied in this round where it waits",
        "ANOTHER_ROUND": "the retry names another round than the one where the work stands",
    }
