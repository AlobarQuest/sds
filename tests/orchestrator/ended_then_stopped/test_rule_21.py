"""Rule 21: each act on work that ended and stopped, on ended work that's late, or on stopped work
the client cancels, sent twice is kept once and does no more. And the Warden's close of late work at
Watch and report has that stage's time limit to take effect, so the same close sent again isn't
taken as the second close, which would end the work with its branches there."""

import pytest

from sds.intake.answers import STORED, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import Spy
from tests.orchestrator.closed_entry_text.conftest import cancel, close
from tests.orchestrator.ended_then_stopped.conftest import place_of, stop
from tests.orchestrator.ended_then_stopped.test_the_acts import (
    CLOSED,
    PAST,
    ended_then_late,
    ended_then_stopped,
    retry,
)
from tests.orchestrator.watch_and_report.conftest import Watching


def stopped():
    flow = Watching().run_to(Stage.VERIFY)
    stop(flow)
    return flow


ACTS = {
    "a close of a stop at Verify": (close, lambda: ended_then_stopped(Stage.VERIFY, "closed").flow),
    "a retry of a stop at Verify": (retry, lambda: ended_then_stopped(Stage.VERIFY, "closed").flow),
    "a close of late ended work": (close, lambda: ended_then_late("cancelled").flow),
    "a cancel of stopped work": (cancel, stopped),
}


@pytest.mark.parametrize("name", ACTS)
def test_rule_21_an_act_sent_twice_is_kept_once(name):
    act, make = ACTS[name]
    flow = make()
    assert act(flow) == STORED
    kept = list(flow.record.kept)
    assert act(flow).taken is Taken.REFUSED
    assert flow.record.kept == kept


@pytest.mark.parametrize("name", ACTS)
def test_rule_21_an_act_that_loses_to_the_same_act_is_stored_as_already_done(name):
    act, make = ACTS[name]
    flow = make()
    kept = len(flow.record.kept)
    assert act(flow, record=Spy(flow.record, before_add=lambda: act(flow))) == STORED
    assert len(flow.record.kept) == kept + 1


def test_rule_21_a_close_of_late_work_at_watch_and_report_sent_again_isnt_a_second_close():
    watching = Watching()
    flow = watching.run_to(Stage.WATCH_AND_REPORT)
    flow.now += PAST
    assert close(flow) == STORED
    kept = list(flow.record.kept)
    flow.now += flow.limits.of(Stage.WATCH_AND_REPORT)
    assert close(flow) == CLOSED
    assert flow.record.kept == kept
    assert place_of(flow).closed_again is None
    assert flow.orchestrator.past_limit(flow.work, flow.now) is not None
    assert watching.run().kind is StepKind.FINISHED


def test_rule_21_work_that_close_didnt_end_within_the_limit_may_be_closed_again():
    flow = Watching().run_to(Stage.WATCH_AND_REPORT)
    flow.now += PAST
    assert close(flow) == STORED
    flow.now += PAST
    assert flow.orchestrator.past_limit(flow.work, flow.now) is not None
    assert close(flow) == STORED
    assert flow.step().kind is StepKind.CLOSED
