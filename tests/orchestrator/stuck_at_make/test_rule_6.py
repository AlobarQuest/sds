"""Rule 6, for work stuck or waiting at Make (D-165): the record says the work is stuck there, the
Warden's retry that names the stuck entry answers it, and work the Warden closes there goes on to
Watch and report with a "nothing was needed" line at Verify and at Release (D-148, D-151)."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Moved, Outcome, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck_at_make.conftest import (
    add_reply,
    place_of,
    retried_entry,
    stuck_entry,
)

CLOSED_LINE = "nothing was needed, because the Warden closed the work"


def test_rule_6_a_stuck_entry_at_make_is_where_the_work_stands(flow, stuck):
    entry = stuck()
    place = place_of(flow)
    assert (place.stage, place.stuck) == (Stage.MAKE, entry)


def test_rule_6_the_wardens_retry_naming_it_answers_it(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck is None


def test_rule_6_a_retry_answers_only_the_stuck_entry_it_names(flow, stuck):
    first = stuck()
    add_reply(flow, "install again")
    later = stuck_entry(flow, "install again")
    flow.record.add(later)
    flow.record.add(retried_entry(flow, first.call_name))
    assert place_of(flow).stuck == later


@pytest.mark.parametrize("how", ["stuck", "waiting"])
def test_rule_6_work_closed_at_make_goes_on_with_nothing_needed_at_verify_and_release(
    flow, request, close, how
):
    request.getfixturevalue(how)()
    lines = flow.lines()
    assert close() == STORED
    [closed] = flow.of(Closed)
    assert closed.stage is Stage.MAKE
    assert flow.step().kind is StepKind.MOVED
    new = [
        line for line in flow.of(StageLine) if (line.stage, line.round, line.outcome) not in lines
    ]
    assert [(line.stage, line.outcome, line.line) for line in new] == [
        (Stage.VERIFY, Outcome.NOTHING_NEEDED, CLOSED_LINE),
        (Stage.RELEASE, Outcome.NOTHING_NEEDED, CLOSED_LINE),
    ]
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
    assert not any(line.stage is Stage.MAKE for line in new)
    assert flow.run().kind is StepKind.FINISHED
