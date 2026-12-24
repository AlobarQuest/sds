"""Rule 29: the last release reads none of these entries as this one does, so an act sent for work
that stands so is refused, in the words it was, and no page offers one."""

import pytest

from sds.instance.web.may_do import TheWardenMay, the_client_may
from sds.orchestrator.cancelling import CantCancel, refusal_to_cancel
from sds.orchestrator.closing import CantClose, refusal_to_close
from sds.orchestrator.retrying import CantRetry, refusal_to_retry
from sds.orchestrator.stages import Stage
from sds.orchestrator.waiting import past_its_limit
from tests.orchestrator.ended_after_make.conftest import ENDED_AT, ENDED_AT_IDS, ended_at
from tests.orchestrator.ended_then_stopped.conftest import place_of, stop
from tests.orchestrator.watch_and_report.conftest import Watching

CLOSE_REFUSED = {"closed": CantClose.CLOSED, "cancelled": CantClose.CANCELLED}
RETRY_REFUSED = {"closed": CantRetry.CLOSED, "cancelled": CantRetry.CANCELLED}


def assert_neither_is_offered(flow, how, at):
    place, kept = place_of(flow), flow.record.entries(flow.work)
    past = past_its_limit(flow.limits, place, at)
    assert refusal_to_close(place, past) is CLOSE_REFUSED[how]
    assert refusal_to_retry(place, past, kept, flow.draft_tries) is RETRY_REFUSED[how]
    may = TheWardenMay(flow.limits, lambda: at, draft_tries=flow.draft_tries)
    assert may(place, kept) == ()


@pytest.mark.parametrize(("stage", "how"), ENDED_AT, ids=ENDED_AT_IDS)
def test_rule_29_ended_work_stopped_before_watch_and_report_is_neither_closed_nor_retried(
    stage, how
):
    flow = ended_at(stage, how).flow
    stop(flow)
    assert_neither_is_offered(flow, how, flow.now)


@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_rule_29_late_ended_work_with_no_stop_isnt_closed_again(how):
    watching = ended_at(Stage.VERIFY, how)
    flow = watching.run_to(Stage.WATCH_AND_REPORT)
    late = flow.now + flow.limits.of(Stage.WATCH_AND_REPORT) * 2
    assert past_its_limit(flow.limits, place_of(flow), late) is not None
    assert_neither_is_offered(flow, how, late)


@pytest.mark.parametrize(
    "stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE, Stage.MAKE, Stage.VERIFY]
)
def test_rule_29_the_client_doesnt_cancel_stopped_work(stage):
    flow = Watching().run_to(stage)
    stop(flow)
    place = place_of(flow)
    assert refusal_to_cancel(place) is CantCancel.STOPPED
    assert the_client_may(place, flow.record.entries(flow.work)) == ()
