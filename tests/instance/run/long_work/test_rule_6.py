"""Rule 6, for work cancelled or closed while a station answers its call: the work waits for the
reply and keeps it before it goes on, so the record says what the call did."""

import pytest

from sds.make.attempt import Ended
from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.stages import Stage
from tests.make.change.conftest import DONE, WRITE, Model


@pytest.mark.parametrize("ends", [Cancelled, Closed])
def test_rule_6_work_that_ends_during_an_attempt_keeps_its_reply_before_it_goes_on(long_flow, ends):
    model = Model(WRITE, DONE)
    flow = long_flow(model)
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()
    by = flow.client if ends is Cancelled else flow.warden
    flow.record.add(
        ends(work=flow.work, stage=Stage.MAKE, round=1, by=by, at=flow.now, account="none")
    )
    flow.runner.one_pass()
    assert flow.place().stage is Stage.MAKE

    flow.finish_the_attempt()
    flow.runner.one_pass()

    assert flow.attempts_ended() == [Ended.DONE]
    assert flow.place().stage is Stage.WATCH_AND_REPORT
