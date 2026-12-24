"""Who may retry or close work waiting at Verify, at Release, or at Watch and report, read from
where it stands and whether it's past its limit (HQ decisions D-135, D-144, D-145, and D-152).

Work is waiting when it stands at Verify, at Release, or at Watch and report, past that stage's
limit, and isn't stuck, finished, closed, cancelled, or stopped; at Verify, with no line. The Warden
may close work past its limit at any stage, and may retry waiting work at Verify and at Release. A
retry is refused while a call at Release has no reply, and when nothing at Release has replied in
the round; a close isn't.
"""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.closing import CantClose, refusal_to_close
from sds.orchestrator.entries import Called, Cancelled, Outcome, Replied, StageLine, Stopped
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place
from sds.orchestrator.retrying import CantRetry, refusal_to_retry
from sds.orchestrator.stages import LAST, Stage
from sds.orchestrator.waiting import WAITS_AT
from sds.propose.draft_tries import MOST_TRIES
from tests.orchestrator.close.conftest import closed
from tests.orchestrator.stuck.conftest import stuck_entry

HOUR = timedelta(hours=1)
CALL = "write-the-candidate"


def replied(flow, call_name=CALL):
    return Replied(
        work=flow.work,
        stage=Stage.RELEASE,
        round=1,
        by=flow.module_actor,
        at=flow.now,
        call_name=call_name,
        reply=Reply(flow.module_actor, "made-up words"),
    )


def called(flow, name="another-call"):
    call = ModuleCall(name=name, ask="made-up", module="module-1")
    return Called(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, call=call
    )


def waiting_place(flow, **changes):
    """Work at Release whose call there has its reply."""
    place = Place(
        work=flow.work, stage=Stage.RELEASE, round=1, arrived_at=flow.start, replied=replied(flow)
    )
    return replace(place, **changes)


def past(flow, stage=Stage.RELEASE):
    return PastLimit(flow.work, stage, flow.start, HOUR)


def cancel(flow):
    return Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)


def stop(flow):
    return Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )


def finished(flow):
    line = StageLine(
        work=flow.work,
        stage=LAST,
        round=1,
        by=flow.instance,
        at=flow.now,
        outcome=Outcome.DONE,
        line="done",
    )
    place = waiting_place(flow, stage=LAST, line=line)
    assert place.finished
    return place


def test_waiting_work_may_be_retried(flow):
    assert refusal_to_retry(waiting_place(flow), past(flow), (), MOST_TRIES) is None


def test_waiting_work_may_be_closed(flow):
    assert refusal_to_close(waiting_place(flow), past(flow)) is None


def test_work_at_release_within_its_limit_is_refused_both_acts(flow):
    assert (
        refusal_to_retry(waiting_place(flow), None, (), MOST_TRIES)
        is CantRetry.NOT_STUCK_OR_WAITING
    )
    assert refusal_to_close(waiting_place(flow), None) is CantClose.DIDNT_COME_TO_THE_WARDEN


def test_work_waiting_at_watch_and_report_may_be_closed_and_is_refused_a_retry(flow):
    place = waiting_place(flow, stage=Stage.WATCH_AND_REPORT)
    past_there = past(flow, Stage.WATCH_AND_REPORT)
    assert refusal_to_close(place, past_there) is None
    assert refusal_to_retry(place, past_there, (), MOST_TRIES) is CantRetry.NOT_STUCK_OR_WAITING


def test_work_waiting_at_verify_may_be_retried_and_closed(flow):
    place = waiting_place(flow, stage=Stage.VERIFY)
    past_there = past(flow, Stage.VERIFY)
    assert refusal_to_retry(place, past_there, (), MOST_TRIES) is None
    assert refusal_to_close(place, past_there) is None


def test_work_at_verify_within_its_limit_is_refused_both_acts(flow):
    place = waiting_place(flow, stage=Stage.VERIFY)
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.NOT_STUCK_OR_WAITING
    assert refusal_to_close(place, None) is CantClose.DIDNT_COME_TO_THE_WARDEN


def test_work_with_verifys_line_past_its_limit_may_be_closed_and_is_refused_a_retry(flow):
    line = StageLine(
        work=flow.work,
        stage=Stage.VERIFY,
        round=1,
        by=flow.instance,
        at=flow.now,
        outcome=Outcome.DONE,
        line="done",
    )
    place = waiting_place(flow, stage=Stage.VERIFY, line=line)
    past_there = past(flow, Stage.VERIFY)
    assert refusal_to_retry(place, past_there, (), MOST_TRIES) is CantRetry.NOT_STUCK_OR_WAITING
    assert refusal_to_close(place, past_there) is None
    assert refusal_to_close(place, None) is CantClose.DIDNT_COME_TO_THE_WARDEN


def test_work_stopped_at_verify_may_be_closed_and_is_refused_a_retry(flow):
    place = waiting_place(flow, stage=Stage.VERIFY, stopped=stop(flow))
    past_there = past(flow, Stage.VERIFY)
    assert refusal_to_retry(place, past_there, (), MOST_TRIES) is CantRetry.STOPPED
    assert refusal_to_close(place, past_there) is None


def test_work_at_watch_and_report_within_its_limit_is_refused_both_acts(flow):
    place = waiting_place(flow, stage=Stage.WATCH_AND_REPORT)
    assert refusal_to_retry(place, None, (), MOST_TRIES) is CantRetry.NOT_STUCK_OR_WAITING
    assert refusal_to_close(place, None) is CantClose.DIDNT_COME_TO_THE_WARDEN


@pytest.mark.parametrize(
    "stage",
    [stage for stage in Stage if stage not in WAITS_AT],
)
def test_work_past_its_limit_before_make_may_be_closed_and_is_refused_a_retry(flow, stage):
    place = waiting_place(flow, stage=stage)
    assert (
        refusal_to_retry(place, past(flow, stage), (), MOST_TRIES) is CantRetry.NOT_STUCK_OR_WAITING
    )
    assert refusal_to_close(place, past(flow, stage)) is None


@pytest.mark.parametrize(
    ("ended", "retry_refusal", "close_refusal"),
    [
        ("closed", CantRetry.CLOSED, CantClose.CLOSED),
        ("cancelled", CantRetry.CANCELLED, CantClose.CANCELLED),
        ("stopped", CantRetry.STOPPED, None),
    ],
)
def test_an_ended_or_stopped_place_keeps_its_refusal_ahead_of_waiting(
    flow, ended, retry_refusal, close_refusal
):
    given = {
        "closed": closed(flow, stage=Stage.RELEASE),
        "cancelled": cancel(flow),
        "stopped": stop(flow),
    }
    place = waiting_place(flow, **{ended: given[ended]})
    assert refusal_to_retry(place, past(flow), (), MOST_TRIES) is retry_refusal
    assert refusal_to_close(place, past(flow)) is close_refusal


def test_finished_work_keeps_its_refusal_ahead_of_waiting(flow):
    assert refusal_to_retry(finished(flow), past(flow, LAST), (), MOST_TRIES) is CantRetry.FINISHED
    assert refusal_to_close(finished(flow), past(flow, LAST)) is CantClose.FINISHED


def test_a_call_that_is_out_refuses_the_retry_and_not_the_close(flow):
    place = waiting_place(flow, unanswered=called(flow))
    assert refusal_to_retry(place, past(flow), (), MOST_TRIES) is CantRetry.A_CALL_IS_OUT
    assert refusal_to_close(place, past(flow)) is None


def test_nothing_replied_refuses_the_retry_and_not_the_close(flow):
    place = waiting_place(flow, replied=None)
    assert refusal_to_retry(place, past(flow), (), MOST_TRIES) is CantRetry.NOTHING_REPLIED
    assert refusal_to_close(place, past(flow)) is None


def test_stuck_work_past_its_limit_is_retried_as_stuck(flow):
    """A call that's out, or no reply, refuses only waiting work: stuck work has its own call."""
    place = waiting_place(flow, stuck=stuck_entry(flow), unanswered=called(flow), replied=None)
    assert refusal_to_retry(place, past(flow), (), MOST_TRIES) is None


def test_the_new_refusals_say_their_own_text():
    assert CantRetry.NOT_STUCK_OR_WAITING.value == (
        "the work isn't stuck at Make, Release, or Watch and report, or waiting at Make, "
        "Verify, or Release past its time limit, or at Propose past its time limit with every try "
        "of its draft used, or waiting at Watch and report past its time limit on a failed health "
        "check SDS couldn't say was failing before the merge, for a candidate with no statement"
    )
    assert CantRetry.A_CALL_IS_OUT.value == "a call is still out; the conveyor asks it again"
    assert CantRetry.NOTHING_REPLIED.value == "nothing has replied in this round where it waits"
