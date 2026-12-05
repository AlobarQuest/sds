"""Rule 21, the Warden's close: closed work isn't waiting, so it's never past its limit, and a close
sent again does no harm."""

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.entries import Closed
from sds.orchestrator.stages import Stage


def test_rule_21_work_that_came_to_the_warden_is_past_its_limit_until_its_closed(flow, came, close):
    later = flow.now + flow.limits.of(Stage.PROPOSE) * 2
    assert flow.orchestrator.past_limit(flow.work, later) is not None
    close()
    assert flow.orchestrator.past_limit(flow.work, later) is None


def test_rule_21_a_close_sent_again_is_refused_and_adds_nothing(flow, came, close):
    assert close() == STORED
    assert close().refusal is Refusal.CANT_CLOSE
    assert len(flow.of(Closed)) == 1
